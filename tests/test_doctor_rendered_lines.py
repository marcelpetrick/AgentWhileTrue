# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Pins the exact doctor rows, status words, hints and their display order."""

import fcntl
import json
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from agent_while_true import doctor
from agent_while_true.config import Config, Policy
from agent_while_true.doctor import Check, Status
from agent_while_true.terminal.base import SessionRef, TerminalSession

_SESSION = TerminalSession(
    ref=SessionRef("konsole", "org.kde.konsole-1", "/Sessions/7"),
    shell_pid=1,
    foreground_pid=1,
    title="",
)


class _Konsole:
    """A Konsole stand-in that records the probe and never touches a bus."""

    def __init__(
        self,
        *,
        available=True,
        services=(),
        sessions=(),
        send_fails=False,
        services_raise=None,
    ):
        self._available = available
        self._services = list(services)
        self._sessions = list(sessions)
        self._send_fails = send_fails
        self._services_raise = services_raise
        self.sent: list[tuple[SessionRef, str]] = []
        self.disconnected = 0

    def disconnect(self) -> None:
        self.disconnected += 1

    def is_available(self) -> bool:
        return self._available

    def services(self) -> list[str]:
        if self._services_raise is not None:
            raise self._services_raise
        return self._services

    def list_sessions(self):
        return self._sessions

    def send_text(self, ref, text: str) -> None:
        self.sent.append((ref, text))
        if self._send_fails:
            raise RuntimeError("disabled")


def _rendered(checks) -> list[str]:
    return [check.render() for check in checks]


# -- Check.render and render ------------------------------------------------


def test_a_check_row_pads_the_name_and_status_columns() -> None:
    assert Check("Linux", Status.OK, "6.1").render() == "Linux                  OK    6.1"
    assert Check("x", Status.FAIL).render() == "x                      FAIL"
    assert Check("Auto mode", Status.WARN, "disabled").render() == (
        "Auto mode              WARN  disabled"
    )


def test_the_report_has_a_title_and_a_blank_line_before_the_rows() -> None:
    text = doctor.render([Check("Linux", Status.OK, "6.1"), Check("qdbus", Status.WARN, "old")])
    assert text == (
        "Agent While True Doctor\n"
        "\n"
        "Linux                  OK    6.1\n"
        "qdbus                  WARN  old"
    )


def test_exit_code_is_zero_for_warnings_and_one_for_any_failure() -> None:
    assert doctor.exit_code([]) == 0
    assert doctor.exit_code([Check("a", Status.WARN), Check("b", Status.OK)]) == 0
    assert doctor.exit_code([Check("a", Status.OK), Check("b", Status.FAIL)]) == 1


# -- the auto-mode verdict --------------------------------------------------


def test_the_verdict_names_the_first_blocking_row() -> None:
    checks = [
        Check("Linux", Status.OK),
        Check("qdbus", Status.FAIL),
        Check("Konsole D-Bus", Status.FAIL),
    ]
    assert doctor._auto_mode_verdict(checks, Config()) == Check(
        "Auto mode", Status.FAIL, "blocked by: qdbus"
    )


def test_the_verdict_reports_a_disabled_policy_and_otherwise_safe() -> None:
    disabled = Config(policy=Policy(resume_after_reset=False))
    assert doctor._auto_mode_verdict([Check("a", Status.WARN)], disabled) == Check(
        "Auto mode", Status.WARN, "disabled by policy"
    )
    assert doctor._auto_mode_verdict([Check("a", Status.WARN)], Config()) == Check(
        "Auto mode", Status.OK, "SAFE"
    )


# -- host rows ----------------------------------------------------------------


def test_privilege_rows(monkeypatch) -> None:
    monkeypatch.setattr(doctor.os, "geteuid", lambda: 0)
    monkeypatch.setattr(doctor.os, "getuid", lambda: 0)
    assert doctor.check_privileges() == Check(
        "Privileges", Status.WARN, "running as root; use your desktop user"
    )
    monkeypatch.setattr(doctor.os, "geteuid", lambda: 1001)
    monkeypatch.setattr(doctor.os, "getuid", lambda: 1000)
    assert doctor.check_privileges() == Check("Privileges", Status.WARN, "setuid context")
    monkeypatch.setattr(doctor.os, "geteuid", lambda: 1000)
    assert doctor.check_privileges() == Check("Privileges", Status.OK, "uid=1000")


def test_platform_rows(monkeypatch) -> None:
    monkeypatch.setattr(doctor.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(doctor.platform, "release", lambda: "23.0")
    assert doctor.check_platform() == Check("Linux", Status.FAIL, "Darwin")
    monkeypatch.setattr(doctor.platform, "system", lambda: "Linux")
    assert doctor.check_platform() == Check("Linux", Status.OK, "23.0")


@pytest.mark.parametrize(
    ("release", "expected"),
    [
        ({"ID": "Arch"}, Check("Distribution", Status.OK, "arch")),
        ({"ID_LIKE": "arch"}, Check("Distribution", Status.OK, "Arch family")),
        (
            {"ID": "manjaro", "PRETTY_NAME": "Manjaro Linux"},
            Check("Distribution", Status.OK, "Manjaro Linux"),
        ),
        (
            {"ID": "endeavouros", "ID_LIKE": "Debian ARCH", "PRETTY_NAME": "EndeavourOS"},
            Check("Distribution", Status.OK, "EndeavourOS"),
        ),
        (
            {"ID": "ubuntu", "ID_LIKE": "debian", "PRETTY_NAME": "Ubuntu 24.04"},
            Check("Distribution", Status.WARN, "Ubuntu 24.04; not validated"),
        ),
        ({"ID": "Fedora"}, Check("Distribution", Status.WARN, "fedora; not validated")),
        (
            {"ID_LIKE": "archlinux"},
            Check("Distribution", Status.WARN, "release information unavailable"),
        ),
        ({}, Check("Distribution", Status.WARN, "release information unavailable")),
    ],
)
def test_distribution_rows(monkeypatch, release, expected) -> None:
    monkeypatch.setattr(doctor.platform, "freedesktop_os_release", lambda: release)
    assert doctor.check_distribution() == expected


def test_an_unreadable_os_release_reads_as_unavailable(monkeypatch) -> None:
    def unreadable():
        raise OSError("missing")

    monkeypatch.setattr(doctor.platform, "freedesktop_os_release", unreadable)
    assert doctor.check_distribution() == Check(
        "Distribution", Status.WARN, "release information unavailable"
    )


def test_desktop_rows(monkeypatch) -> None:
    monkeypatch.delenv("XDG_CURRENT_DESKTOP", raising=False)
    monkeypatch.delenv("XDG_SESSION_TYPE", raising=False)
    assert doctor.check_desktop() == Check("KDE Plasma", Status.WARN, "not detected")
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "GNOME")
    assert doctor.check_desktop() == Check("KDE Plasma", Status.WARN, "GNOME")
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "kde")
    assert doctor.check_desktop() == Check("KDE Plasma", Status.OK, "kde (unknown session)")
    monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
    assert doctor.check_desktop() == Check("KDE Plasma", Status.OK, "kde (wayland)")


def test_qdbus_rows(monkeypatch) -> None:
    monkeypatch.setattr(doctor, "find_qdbus", lambda: None)
    assert doctor.check_qdbus() == Check("qdbus", Status.FAIL, "install qdbus6 (qt6-tools)")
    monkeypatch.setattr(doctor, "find_qdbus", lambda: "/usr/bin/qdbus6")
    assert doctor.check_qdbus() == Check("qdbus", Status.OK, "/usr/bin/qdbus6")


def test_optional_rows(monkeypatch) -> None:
    monkeypatch.setattr(doctor.shutil, "which", lambda name: None)
    assert doctor.check_optional("fzf") == Check("fzf", Status.OK, "not installed (optional)")
    monkeypatch.setattr(doctor.shutil, "which", lambda name: f"/usr/bin/{name}")
    assert doctor.check_optional("jq") == Check("jq", Status.OK, "/usr/bin/jq")


# -- Konsole rows -------------------------------------------------------------


def test_konsole_rows_without_a_bus() -> None:
    konsole = _Konsole(available=False)
    assert _rendered(doctor.check_konsole(konsole)) == [
        "Konsole D-Bus          FAIL  no session bus or no qdbus",
        "Konsole sessions       FAIL  cannot enumerate",
        "Konsole input          FAIL  cannot probe",
    ]
    assert konsole.sent == []


def test_konsole_rows_when_the_bus_breaks_name_only_the_error_type() -> None:
    konsole = _Konsole(services_raise=PermissionError("secret detail"))
    assert _rendered(doctor.check_konsole(konsole)) == [
        "Konsole D-Bus          FAIL  PermissionError",
        "Konsole sessions       FAIL  cannot enumerate",
        "Konsole input          FAIL  cannot probe",
    ]


def test_konsole_rows_without_a_running_konsole() -> None:
    assert _rendered(doctor.check_konsole(_Konsole())) == [
        "Konsole D-Bus          WARN  no Konsole running",
        "Konsole sessions       WARN  0 found",
        "Konsole input          WARN  no session to probe",
    ]


def test_konsole_rows_with_services_but_no_session() -> None:
    konsole = _Konsole(services=["a", "b"])
    assert _rendered(doctor.check_konsole(konsole)) == [
        "Konsole D-Bus          OK    2 service(s)",
        "Konsole sessions       OK    0 session(s)",
        "Konsole input          WARN  no session to probe",
    ]
    assert konsole.sent == []


def test_konsole_input_probe_sends_empty_text_to_the_first_session() -> None:
    other = TerminalSession(
        ref=SessionRef("konsole", "org.kde.konsole-1", "/Sessions/8"),
        shell_pid=2,
        foreground_pid=2,
        title="",
    )
    konsole = _Konsole(services=["a"], sessions=[_SESSION, other])
    assert _rendered(doctor.check_konsole(konsole)) == [
        "Konsole D-Bus          OK    1 service(s)",
        "Konsole sessions       OK    2 session(s)",
        "Konsole input          OK    sendText permitted",
    ]
    assert konsole.sent == [(_SESSION.ref, "")]


def test_konsole_input_disabled_names_the_setting() -> None:
    konsole = _Konsole(services=["a"], sessions=[_SESSION], send_fails=True)
    rows = doctor.check_konsole(konsole)
    assert rows[2] == Check(
        "Konsole input",
        Status.FAIL,
        "disabled; enable KonsoleWindow/EnableSecuritySensitiveDBusAPI and restart Konsole",
    )
    assert _rendered(rows[:2]) == [
        "Konsole D-Bus          OK    1 service(s)",
        "Konsole sessions       OK    1 session(s)",
    ]


# -- provider rows ------------------------------------------------------------


def test_tool_version_runs_the_resolved_path_with_a_bounded_timeout(monkeypatch) -> None:
    calls = []

    def run(argv, **kwargs):
        calls.append((argv, kwargs))
        return SimpleNamespace(stdout="  codex-cli 1.2.3\nsecond line\n")

    monkeypatch.setattr(doctor.shutil, "which", lambda name: f"/opt/{name}")
    monkeypatch.setattr(doctor.subprocess, "run", run)

    assert doctor._tool_version("codex", "--version") == "codex-cli 1.2.3"
    assert calls == [
        (
            ["/opt/codex", "--version"],
            {"capture_output": True, "text": True, "timeout": 15.0, "check": False},
        )
    ]


def test_tool_version_is_empty_for_blank_output_or_a_failed_run(monkeypatch) -> None:
    monkeypatch.setattr(doctor.shutil, "which", lambda name: "/opt/codex")
    monkeypatch.setattr(doctor.subprocess, "run", lambda *a, **k: SimpleNamespace(stdout=" \n"))
    assert doctor._tool_version("codex") == ""
    for error in (OSError("x"), subprocess.TimeoutExpired("codex", 15)):

        def fail(*args, error=error, **kwargs):
            raise error

        monkeypatch.setattr(doctor.subprocess, "run", fail)
        assert doctor._tool_version("codex") == ""


def test_agent_rows(monkeypatch) -> None:
    adapter = SimpleNamespace(verified_versions=("1.0.0", "1.4.2"))
    versions = {"codex": None}
    monkeypatch.setattr(doctor, "_tool_version", lambda name, *args: versions[name])
    assert doctor.check_agent("codex", "--version") == Check("Codex", Status.WARN, "not installed")
    versions["codex"] = ""
    assert doctor.check_agent("codex", adapter=adapter) == Check("Codex", Status.OK, "installed")
    versions["codex"] = "codex-cli 1.4.2"
    assert doctor.check_agent("codex", adapter=adapter) == Check(
        "Codex", Status.OK, "codex-cli 1.4.2"
    )
    versions["codex"] = "codex-cli 1.4.3"
    assert doctor.check_agent("codex", adapter=adapter) == Check(
        "Codex",
        Status.WARN,
        "codex-cli 1.4.3; patterns read against 1.4.2, verify the prompts",
    )
    # Without verified versions nothing is compared.
    empty = SimpleNamespace(verified_versions=())
    assert doctor.check_agent("codex", adapter=empty).status is Status.OK


def test_release_reads_the_first_dotted_number() -> None:
    assert doctor._release("tool 2.1.283 (Claude Code)") == (2, 1, 283)
    assert doctor._release("version 10.2") == (10, 2)
    assert doctor._release("v10.2") is None
    assert doctor._release("build 7") is None


def test_codex_app_server_rows(monkeypatch) -> None:
    calls = []
    returncode = 0

    def run(argv, **kwargs):
        calls.append(kwargs)
        return SimpleNamespace(returncode=returncode)

    monkeypatch.setattr(doctor.shutil, "which", lambda name: None)
    assert doctor.check_codex_app_server() == Check(
        "Codex app-server", Status.WARN, "Codex not installed"
    )
    monkeypatch.setattr(doctor.shutil, "which", {"codex": "/opt/codex"}.get)
    monkeypatch.setattr(doctor.subprocess, "run", run)
    assert doctor.check_codex_app_server() == Check("Codex app-server", Status.OK, "supported")
    returncode = 1
    assert doctor.check_codex_app_server() == Check(
        "Codex app-server", Status.WARN, "not supported"
    )
    assert calls[0] == {
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "timeout": 15.0,
        "check": False,
    }

    def fail(*args, **kwargs):
        raise subprocess.TimeoutExpired("codex", 15)

    monkeypatch.setattr(doctor.subprocess, "run", fail)
    assert doctor.check_codex_app_server() == Check(
        "Codex app-server", Status.WARN, "capability probe failed"
    )

    def broken(*args, **kwargs):
        raise OSError("broken")

    monkeypatch.setattr(doctor.subprocess, "run", broken)
    assert doctor.check_codex_app_server().detail == "capability probe failed"


# -- Claude quota bridge --------------------------------------------------------


def _bridge(tmp_path: Path, status_line, *, install=True, mode=0o700) -> tuple[Path, Path]:
    settings = tmp_path / "settings.json"
    target = tmp_path / "proxy.sh"
    if install:
        target.write_text("#!/bin/sh\n", encoding="utf-8")
        target.chmod(mode)
    document = status_line(target) if callable(status_line) else status_line
    settings.write_text(json.dumps(document), encoding="utf-8")
    return settings, target


def _line(**updates):
    def build(target: Path):
        line = {
            "type": "command",
            "command": f"AGENT_WHILE_TRUE_CLAUDE_PID=$PPID {target}",
            "refreshInterval": 60,
        }
        line.update(updates)
        return {"statusLine": line}

    return build


@pytest.mark.parametrize(
    ("document", "detail"),
    [
        ({"statusLine": {"type": "static"}}, "status line is not the quota bridge"),
        ({"other": 1}, "status line is not the quota bridge"),
        ({"statusLine": {"type": "command"}}, "proxy command is not configured"),
        ({"statusLine": {"type": "command", "command": 7}}, "proxy command is not configured"),
        ({"statusLine": {"type": "command", "command": ""}}, "proxy command is not configured"),
        ({"statusLine": {"type": "command", "command": '"x'}}, "proxy command is malformed"),
        ([1], "settings are not an object"),
    ],
)
def test_bridge_rejections_have_exact_hints(tmp_path: Path, document, detail) -> None:
    settings, target = _bridge(tmp_path, document)
    assert doctor.check_claude_bridge(settings, target) == Check(
        "Claude quota bridge", Status.WARN, detail
    )


def test_bridge_reports_malformed_json_and_a_directory(tmp_path: Path) -> None:
    settings = tmp_path / "settings.json"
    settings.write_text("{", encoding="utf-8")
    expected = Check("Claude quota bridge", Status.WARN, "settings unreadable or malformed")
    assert doctor.check_claude_bridge(settings, tmp_path / "p") == expected
    assert doctor.check_claude_bridge(tmp_path, tmp_path / "p") == expected


@pytest.mark.parametrize(
    ("interval", "status"),
    [(0, Status.WARN), (1, Status.OK), (60, Status.OK), (61, Status.WARN), (True, Status.WARN)],
)
def test_bridge_refresh_interval_bounds(tmp_path: Path, interval, status) -> None:
    settings, target = _bridge(tmp_path, _line(refreshInterval=interval))
    check = doctor.check_claude_bridge(settings, target)
    assert check.status is status
    if status is Status.WARN:
        assert check == Check(
            "Claude quota bridge", Status.WARN, "refresh interval must be 1-60 seconds"
        )


def test_bridge_without_a_refresh_interval_is_rejected(tmp_path: Path) -> None:
    def build(target: Path):
        return {
            "statusLine": {
                "type": "command",
                "command": f"AGENT_WHILE_TRUE_CLAUDE_PID=$PPID {target}",
            }
        }

    settings, target = _bridge(tmp_path, build)
    assert doctor.check_claude_bridge(settings, target).detail == (
        "refresh interval must be 1-60 seconds"
    )


def test_bridge_binding_and_installation_hints(tmp_path: Path) -> None:
    settings, target = _bridge(tmp_path, lambda target: _line(command=str(target))(target))
    assert doctor.check_claude_bridge(settings, target) == Check(
        "Claude quota bridge", Status.WARN, "process binding is missing"
    )
    settings, target = _bridge(tmp_path, _line(), mode=0o600)
    assert doctor.check_claude_bridge(settings, target) == Check(
        "Claude quota bridge", Status.WARN, "proxy is not executable"
    )
    target.unlink()
    assert doctor.check_claude_bridge(settings, target) == Check(
        "Claude quota bridge", Status.WARN, "proxy is not installed"
    )


def test_bridge_default_paths_follow_the_environment(tmp_path: Path, monkeypatch) -> None:
    data = tmp_path / "data"
    target = data / "agent-while-true" / "claude-statusline-proxy.sh"
    target.parent.mkdir(parents=True)
    target.write_text("#!/bin/sh\n", encoding="utf-8")
    target.chmod(0o700)
    settings = tmp_path / "claude-settings.json"
    settings.write_text(json.dumps(_line()(target)), encoding="utf-8")
    monkeypatch.setenv("CLAUDE_SETTINGS_FILE", str(settings))
    monkeypatch.setenv("XDG_DATA_HOME", str(data))

    assert doctor.check_claude_bridge() == Check(
        "Claude quota bridge", Status.OK, "configured and process-bound"
    )


def test_bridge_default_paths_fall_back_to_home(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("CLAUDE_SETTINGS_FILE", raising=False)
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    target = tmp_path / ".local/share/agent-while-true/claude-statusline-proxy.sh"
    target.parent.mkdir(parents=True)
    target.write_text("#!/bin/sh\n", encoding="utf-8")
    target.chmod(0o700)
    settings = tmp_path / ".claude/settings.json"
    settings.parent.mkdir()
    settings.write_text(json.dumps(_line()(target)), encoding="utf-8")

    assert doctor.check_claude_bridge().status is Status.OK


# -- directories and lock -------------------------------------------------------


def test_writable_dir_creates_a_private_nested_directory(tmp_path: Path) -> None:
    path = tmp_path / "a" / "b"
    old = os.umask(0o022)
    try:
        assert doctor._writable_dir("State dir", path) == Check("State dir", Status.OK, str(path))
    finally:
        os.umask(old)
    assert path.stat().st_mode & 0o777 == 0o700
    # Existing directories are fine too.
    assert doctor._writable_dir("Log dir", path).status is Status.OK


def test_writable_dir_reports_the_os_reason_and_unwritable(tmp_path: Path, monkeypatch) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("", encoding="utf-8")
    assert doctor._writable_dir("Runtime dir", blocker / "sub") == Check(
        "Runtime dir", Status.FAIL, f"{blocker / 'sub'}: Not a directory"
    )
    seen = []

    def access(path, mode):
        seen.append(mode)
        return False

    monkeypatch.setattr(doctor.os, "access", access)
    assert doctor._writable_dir("State dir", tmp_path) == Check(
        "State dir", Status.FAIL, f"{tmp_path}: not writable"
    )
    assert seen == [os.W_OK]


def test_lock_row_is_released_after_the_probe(tmp_path: Path) -> None:
    config = Config(runtime_dir=tmp_path / "run")
    lock_path = tmp_path / "run" / "agent-while-true.lock"
    expected = Check("Single instance", Status.OK, str(lock_path))
    assert doctor.check_lock(config) == expected
    assert doctor.check_lock(config) == expected


def test_lock_row_warns_when_another_holder_has_it(tmp_path: Path) -> None:
    config = Config(runtime_dir=tmp_path)
    fd = os.open(tmp_path / "agent-while-true.lock", os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert doctor.check_lock(config) == Check(
            "Single instance", Status.WARN, "another agent-while-true is running"
        )
    finally:
        os.close(fd)


def test_lock_row_fails_with_the_os_error(tmp_path: Path, monkeypatch) -> None:
    def refuse(self) -> None:
        raise PermissionError("read-only runtime dir")

    monkeypatch.setattr(doctor.SingleInstanceLock, "acquire", refuse)
    assert doctor.check_lock(Config(runtime_dir=tmp_path)) == Check(
        "Single instance", Status.FAIL, "read-only runtime dir"
    )


# -- the whole report -------------------------------------------------------------


def test_the_full_report_lists_every_row_in_display_order(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(doctor.platform, "system", lambda: "Linux")
    monkeypatch.setattr(doctor.platform, "release", lambda: "6.12.1")
    monkeypatch.setattr(
        doctor.platform,
        "freedesktop_os_release",
        lambda: {"ID": "manjaro", "PRETTY_NAME": "Manjaro Linux"},
    )
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "KDE")
    monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
    monkeypatch.setattr(doctor.os, "geteuid", lambda: 1000)
    monkeypatch.setattr(doctor.os, "getuid", lambda: 1000)
    monkeypatch.setattr(doctor, "find_qdbus", lambda: "/usr/bin/qdbus6")
    monkeypatch.setattr(doctor.shutil, "which", lambda name: None)
    monkeypatch.setenv("CLAUDE_SETTINGS_FILE", str(tmp_path / "missing.json"))
    config = Config(
        state_dir=tmp_path / "state",
        runtime_dir=tmp_path / "run",
        log_file=tmp_path / "logs" / "a.log",
    )
    konsole = _Konsole(services=["a"], sessions=[_SESSION])

    checks = doctor.run(config, adapter_factory=lambda: konsole)

    assert konsole.disconnected == 1
    assert doctor.render(checks).splitlines() == [
        "Agent While True Doctor",
        "",
        "Linux                  OK    6.12.1",
        "Distribution           OK    Manjaro Linux",
        "KDE Plasma             OK    KDE (wayland)",
        "Privileges             OK    uid=1000",
        "qdbus                  OK    /usr/bin/qdbus6",
        "Konsole D-Bus          OK    1 service(s)",
        "Konsole sessions       OK    1 session(s)",
        "Konsole input          OK    sendText permitted",
        "Codex                  WARN  not installed",
        "Codex app-server       WARN  Codex not installed",
        "Claude                 WARN  not installed",
        "Claude quota bridge    WARN  not configured",
        "fzf                    OK    not installed (optional)",
        "jq                     OK    not installed (optional)",
        f"State dir              OK    {tmp_path / 'state'}",
        f"Runtime dir            OK    {tmp_path / 'run'}",
        f"Log dir                OK    {tmp_path / 'logs'}",
        f"Single instance        OK    {tmp_path / 'run' / 'agent-while-true.lock'}",
        "Auto mode              OK    SAFE",
    ]


def test_the_full_report_checks_agents_against_their_verified_versions(
    tmp_path: Path, monkeypatch
) -> None:
    seen = []

    def tool_version(name, *args):
        seen.append((name, args))
        return f"{name} 999.0.0"

    monkeypatch.setattr(doctor, "_tool_version", tool_version)
    monkeypatch.setattr(doctor.shutil, "which", lambda name: None)
    monkeypatch.setattr(doctor.platform, "system", lambda: "Linux")
    monkeypatch.setattr(doctor, "find_qdbus", lambda: "/usr/bin/qdbus6")
    checks = doctor.run(
        Config(state_dir=tmp_path / "s", runtime_dir=tmp_path / "r"),
        adapter_factory=lambda: _Konsole(available=False),
    )
    by_name = {check.name: check for check in checks}
    assert seen == [("codex", ("--version",)), ("claude", ("--version",))]
    assert by_name["Codex"].detail.startswith("codex 999.0.0; patterns read against ")
    assert by_name["Claude"].detail.startswith("claude 999.0.0; patterns read against ")
    assert checks[-1] == Check("Auto mode", Status.FAIL, "blocked by: Konsole D-Bus")
