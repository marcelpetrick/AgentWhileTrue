# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Environment diagnostics.

``agent-while-true doctor`` exists so that an unsupported environment says so in one
screen instead of being discovered as a silent no-op hours later. It reports on
everything the supervisor depends on, and - importantly - states whether
automatic mode is currently safe, since that is the question the user actually
has.
"""

import json
import os
import platform
import re
import shlex
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from agent_while_true.config import Config
from agent_while_true.lock import LockHeldError, SingleInstanceLock
from agent_while_true.providers import CLAUDE, CODEX, ProviderAdapter
from agent_while_true.terminal.konsole import KonsoleAdapter, find_qdbus

_VERSION_TIMEOUT_SECONDS = 15.0


class Status(StrEnum):
    OK = "OK"
    WARN = "WARN"
    FAIL = "FAIL"


@dataclass(frozen=True, slots=True)
class Check:
    """One diagnostic line."""

    name: str
    status: Status
    detail: str = ""

    def render(self) -> str:
        return f"{self.name:<22} {self.status.value:<5} {self.detail}".rstrip()


def _tool_version(executable: str, *args: str) -> str | None:
    path = shutil.which(executable)
    if path is None:
        return None
    try:
        completed = subprocess.run(
            [path, *args],
            capture_output=True,
            text=True,
            timeout=_VERSION_TIMEOUT_SECONDS,
            check=False,
        )
    except OSError, subprocess.TimeoutExpired:
        return ""
    return completed.stdout.strip().splitlines()[0] if completed.stdout.strip() else ""


def _writable_dir(label: str, path: Path) -> Check:
    """Check that a directory exists, is ours, and can be written to.

    The label is passed in because all three of these directories can resolve
    to the same place, and three rows reading "agent-while-true" would tell the
    reader nothing about which one is which.
    """
    name = label
    try:
        path.mkdir(parents=True, exist_ok=True, mode=0o700)
    except OSError as exc:
        return Check(name, Status.FAIL, f"{path}: {exc.strerror}")
    if not os.access(path, os.W_OK):
        return Check(name, Status.FAIL, f"{path}: not writable")
    return Check(name, Status.OK, str(path))


def check_privileges() -> Check:
    """Running as root is not needed and makes every bug more expensive."""
    if os.geteuid() == 0:
        return Check("Privileges", Status.WARN, "running as root; use your desktop user")
    if os.geteuid() != os.getuid():
        return Check("Privileges", Status.WARN, "setuid context")
    return Check("Privileges", Status.OK, f"uid={os.getuid()}")


def check_platform() -> Check:
    if platform.system() != "Linux":
        return Check("Linux", Status.FAIL, platform.system())
    return Check("Linux", Status.OK, platform.release())


def check_distribution() -> Check:
    """Report the tested Arch-family target without rejecting other Linuxes."""
    try:
        release = platform.freedesktop_os_release()
    except OSError:
        release = {}
    distro = release.get("ID", "").lower()
    relatives = release.get("ID_LIKE", "").lower().split()
    label = release.get("PRETTY_NAME") or distro
    if distro in {"arch", "manjaro"} or "arch" in relatives:
        return Check("Distribution", Status.OK, label or "Arch family")
    if label:
        return Check("Distribution", Status.WARN, f"{label}; not validated")
    return Check("Distribution", Status.WARN, "release information unavailable")


def check_desktop() -> Check:
    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "")
    session = os.environ.get("XDG_SESSION_TYPE", "")
    if "KDE" not in desktop.upper():
        return Check("KDE Plasma", Status.WARN, desktop or "not detected")
    return Check("KDE Plasma", Status.OK, f"{desktop} ({session or 'unknown session'})")


def check_qdbus() -> Check:
    found = find_qdbus()
    if found is None:
        return Check("qdbus", Status.FAIL, "install qdbus6 (qt6-tools)")
    return Check("qdbus", Status.OK, found)


def check_konsole(adapter: KonsoleAdapter) -> tuple[Check, Check, Check]:
    if not adapter.is_available():
        unavailable = Check("Konsole D-Bus", Status.FAIL, "no session bus or no qdbus")
        return (
            unavailable,
            Check("Konsole sessions", Status.FAIL, "cannot enumerate"),
            Check("Konsole input", Status.FAIL, "cannot probe"),
        )
    try:
        services = adapter.services()
        # Listing sessions asks the bus again, which may be gone by then.
        sessions = adapter.list_sessions() if services else []
    except Exception as exc:  # a broken bus must not crash the diagnostic
        return (
            Check("Konsole D-Bus", Status.FAIL, type(exc).__name__),
            Check("Konsole sessions", Status.FAIL, "cannot enumerate"),
            Check("Konsole input", Status.FAIL, "cannot probe"),
        )
    if not services:
        return (
            Check("Konsole D-Bus", Status.WARN, "no Konsole running"),
            Check("Konsole sessions", Status.WARN, "0 found"),
            Check("Konsole input", Status.WARN, "no session to probe"),
        )
    input_check = Check("Konsole input", Status.WARN, "no session to probe")
    if sessions:
        try:
            # Empty text exercises the security permission without typing.
            adapter.send_text(sessions[0].ref, "")
            input_check = Check("Konsole input", Status.OK, "sendText permitted")
        except Exception:
            input_check = Check(
                "Konsole input",
                Status.FAIL,
                "disabled; enable KonsoleWindow/EnableSecuritySensitiveDBusAPI and restart Konsole",
            )
    return (
        Check("Konsole D-Bus", Status.OK, f"{len(services)} service(s)"),
        Check("Konsole sessions", Status.OK, f"{len(sessions)} session(s)"),
        input_check,
    )


#: A dotted release number anywhere in a `--version` line.
_VERSION_NUMBER = re.compile(r"\b(\d+(?:\.\d+){1,3})\b")


def _release(text: str) -> tuple[int, ...] | None:
    """The first dotted release number in a version line, as comparable ints."""
    found = _VERSION_NUMBER.search(text)
    if found is None:
        return None
    return tuple(int(part) for part in found.group(1).split("."))


def check_agent(name: str, *args: str, adapter: ProviderAdapter | None = None) -> Check:
    version = _tool_version(name, *args)
    if version is None:
        return Check(name.title(), Status.WARN, "not installed")
    if not version:
        return Check(name.title(), Status.OK, "installed")
    drift = _pattern_drift(version, adapter)
    if drift is not None:
        return Check(name.title(), Status.WARN, drift)
    return Check(name.title(), Status.OK, version)


def check_codex_app_server() -> Check:
    """Probe the preferred future Codex interface without starting an agent."""
    path = shutil.which("codex")
    if path is None:
        return Check("Codex app-server", Status.WARN, "Codex not installed")
    try:
        completed = subprocess.run(
            [path, "app-server", "--help"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=_VERSION_TIMEOUT_SECONDS,
            check=False,
        )
    except OSError, subprocess.TimeoutExpired:
        return Check("Codex app-server", Status.WARN, "capability probe failed")
    if completed.returncode != 0:
        return Check("Codex app-server", Status.WARN, "not supported")
    return Check("Codex app-server", Status.OK, "supported")


def check_claude_bridge(
    settings_path: Path | None = None,
    target_path: Path | None = None,
) -> Check:
    """Validate the passive Claude quota bridge without executing its command."""
    # An empty variable means the default, as it does to the installer.
    settings_file = os.environ.get("CLAUDE_SETTINGS_FILE") or "~/.claude/settings.json"
    data_home = os.environ.get("XDG_DATA_HOME") or "~/.local/share"
    try:
        settings = settings_path or Path(settings_file).expanduser()
        target = target_path or (
            Path(data_home).expanduser() / "agent-while-true" / "claude-statusline-proxy.sh"
        )
    except RuntimeError:  # ~user names nobody
        return Check(
            "Claude quota bridge", Status.WARN, "cannot find the home directory of a bridge path"
        )
    try:
        document = json.loads(settings.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return Check("Claude quota bridge", Status.WARN, "not configured")
    except OSError, ValueError:  # also covers settings that are not UTF-8
        return Check("Claude quota bridge", Status.WARN, "settings unreadable or malformed")
    if not isinstance(document, dict):
        return Check("Claude quota bridge", Status.WARN, "settings are not an object")
    status_line = document.get("statusLine")
    if not isinstance(status_line, dict) or status_line.get("type") != "command":
        return Check("Claude quota bridge", Status.WARN, "status line is not the quota bridge")
    command = status_line.get("command")
    if not isinstance(command, str):
        return Check("Claude quota bridge", Status.WARN, "proxy command is not configured")
    try:
        command_words = shlex.split(command)
    except ValueError:
        return Check("Claude quota bridge", Status.WARN, "proxy command is malformed")
    try:
        named = Path(command_words[-1]).expanduser() if command_words else None
    except RuntimeError:  # ~user names nobody
        named = None
    if named is None or named != target.expanduser():
        return Check("Claude quota bridge", Status.WARN, "proxy command is not configured")
    if "AGENT_WHILE_TRUE_CLAUDE_PID=$PPID" not in command_words:
        return Check("Claude quota bridge", Status.WARN, "process binding is missing")
    refresh = status_line.get("refreshInterval")
    if type(refresh) is not int or not 1 <= refresh <= 60:
        return Check("Claude quota bridge", Status.WARN, "refresh interval must be 1-60 seconds")
    if not target.is_file():
        return Check("Claude quota bridge", Status.WARN, "proxy is not installed")
    if not os.access(target, os.X_OK):
        return Check("Claude quota bridge", Status.WARN, "proxy is not executable")
    return Check("Claude quota bridge", Status.OK, "configured and process-bound")


def _pattern_drift(version: str, adapter: ProviderAdapter | None) -> str | None:
    """Warn when the installed provider is newer than the patterns were read against.

    A provider that rewords a banner produces no error at all: the recognizer
    simply stops understanding the screen and the supervisor refuses for a
    reason that looks plausible. That is what happened on 2026-09-20, where
    Codex 0.155.1 changed one apostrophe and no blocked session could be
    continued. Saying it out loud is cheap; noticing it by hand is not.
    """
    if adapter is None or not adapter.verified_versions:
        return None
    installed = _release(version)
    newest = _release(adapter.verified_versions[-1])
    if installed is None or newest is None or installed <= newest:
        return None
    return f"{version}; patterns read against {adapter.verified_versions[-1]}, verify the prompts"


def check_lock(config: Config) -> Check:
    lock = SingleInstanceLock.in_directory(config.resolved_runtime_dir())
    try:
        lock.acquire()
    except LockHeldError:
        return Check("Single instance", Status.WARN, "another agent-while-true is running")
    except OSError as exc:
        return Check("Single instance", Status.FAIL, str(exc))
    lock.release()
    return Check("Single instance", Status.OK, str(lock.path))


def check_optional(name: str) -> Check:
    path = shutil.which(name)
    # Optional means optional: absence is informational, never a failure.
    return Check(name, Status.OK, path or "not installed (optional)")


def run(
    config: Config,
    *,
    adapter_factory: Callable[[], KonsoleAdapter] = KonsoleAdapter,
) -> list[Check]:
    """Run every diagnostic and return the results in display order."""
    adapter = adapter_factory()
    try:
        konsole_bus, konsole_sessions, konsole_input = check_konsole(adapter)
    finally:
        adapter.disconnect()
    checks = [
        check_platform(),
        check_distribution(),
        check_desktop(),
        check_privileges(),
        check_qdbus(),
        konsole_bus,
        konsole_sessions,
        konsole_input,
        check_agent("codex", "--version", adapter=CODEX),
        check_codex_app_server(),
        check_agent("claude", "--version", adapter=CLAUDE),
        check_claude_bridge(),
        check_optional("fzf"),
        check_optional("jq"),
        _writable_dir("State dir", config.resolved_state_dir()),
        _writable_dir("Runtime dir", config.resolved_runtime_dir()),
        _writable_dir("Log dir", config.resolved_log_file().parent),
        check_lock(config),
    ]
    checks.append(_auto_mode_verdict(checks, config))
    return checks


def _auto_mode_verdict(checks: list[Check], config: Config) -> Check:
    """Answer the question the user actually has: can auto mode work here?"""
    blocking = [check for check in checks if check.status is Status.FAIL]
    if blocking:
        return Check("Auto mode", Status.FAIL, f"blocked by: {blocking[0].name}")
    if not config.policy.resume_after_reset:
        return Check("Auto mode", Status.WARN, "disabled by policy")
    return Check("Auto mode", Status.OK, "SAFE")


def render(checks: list[Check]) -> str:
    lines = ["Agent While True Doctor", ""]
    lines.extend(check.render() for check in checks)
    return "\n".join(lines)


def exit_code(checks: list[Check]) -> int:
    """0 when nothing failed, 1 otherwise, so CI and scripts can rely on it."""
    return 1 if any(check.status is Status.FAIL for check in checks) else 0
