# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Display-only provider account identity discovery.

Account emails are sensitive presentation data. They are read once per
session when a dashboard shows them (an interactive watcher, or the service
once a dashboard has attached), kept only in memory, and never passed to the
event logger or state store. The profile alone is cheap and always shown.
Failure to identify an account is rendered as unavailable; identity is never
inferred from quota or process state.
"""

import base64
import binascii
import hashlib
import json
import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

_EMAIL = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
_MAX_AUTH_BYTES = 1024 * 1024
_AUTH_TIMEOUT_SECONDS = 5.0
_PROFILE = re.compile(r"[A-Za-z0-9._-]{1,64}")


@dataclass(frozen=True, slots=True)
class SessionAccount:
    """Display-only account identity for one live provider process."""

    profile: str
    email: str

    def label(self) -> str:
        if self.email == "unavailable":
            return self.profile
        return f"{self.profile} · {self.email}"


def _valid_email(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    email = value.strip()
    if len(email) > 254 or not _EMAIL.fullmatch(email):
        return None
    return email


def _decode_jwt_payload(token: object) -> dict[str, object] | None:
    if not isinstance(token, str) or token.count(".") != 2:
        return None
    try:
        encoded = token.split(".", 2)[1]
        encoded += "=" * (-len(encoded) % 4)
        payload = json.loads(base64.urlsafe_b64decode(encoded))
    except ValueError, TypeError, binascii.Error, json.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None


def _codex_auth(auth_file: Path | None = None) -> dict[str, object] | None:
    """Read an owner-private Codex auth document without exposing its values."""
    path = auth_file or Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")) / "auth.json"
    try:
        stat = path.stat()
        if stat.st_uid != os.getuid() or stat.st_mode & 0o077 or stat.st_size > _MAX_AUTH_BYTES:
            return None
        document = json.loads(path.read_text(encoding="utf-8"))
    except OSError, ValueError, TypeError, json.JSONDecodeError:
        return None
    if not isinstance(document, dict):
        return None
    return document


def codex_email(*, auth_file: Path | None = None) -> str | None:
    """Read only the email claim from Codex's owner-private OAuth ID token."""
    document = _codex_auth(auth_file)
    if document is None:
        return None
    tokens = document.get("tokens")
    if not isinstance(tokens, dict):
        return None
    payload = _decode_jwt_payload(tokens.get("id_token"))
    return _valid_email(payload.get("email")) if payload else None


def codex_account_key(*, auth_file: Path) -> str | None:
    """Return a memory-only opaque key for a positively identified account."""
    document = _codex_auth(auth_file)
    if document is None:
        return None
    tokens = document.get("tokens")
    if not isinstance(tokens, dict):
        return None
    account_id = tokens.get("account_id")
    if not isinstance(account_id, str) or not account_id.strip():
        return None
    return hashlib.sha256(f"codex-account\0{account_id}".encode()).hexdigest()


def _process_environment_value(pid: int, key: str) -> str | None:
    """Read one named value for display discovery without retaining the rest."""
    try:
        raw = (Path("/proc") / str(pid) / "environ").read_bytes()
    except OSError:
        return None
    prefix = f"{key}=".encode()
    for entry in raw.split(b"\0"):
        if entry.startswith(prefix):
            return entry[len(prefix) :].decode(errors="replace")
    return None


def codex_session_account(pid: int) -> SessionAccount:
    """Resolve the Codex home, profile label, and email for one process.

    Zsh expands functions and aliases before spawning Codex, so their names are
    unavailable afterward. A profile-selecting ``CODEX_HOME`` does survive and
    is the reliable distinction between the default and ``codex-dmo`` logins.
    """
    home = _profile_home(pid, "CODEX_HOME", ".codex")
    return SessionAccount(
        _profile_name(home, "codex"), codex_email(auth_file=home / "auth.json") or "unavailable"
    )


def _profile_home(pid: int, variable: str, default: str) -> Path:
    """The provider home a process uses: its own variable, else the default."""
    configured = _process_environment_value(pid, variable)
    return _configured_home(configured) if configured else Path.home() / default


def _configured_home(configured: str) -> Path:
    """The configured home, left as written when its ``~user`` is unknown.

    A shell passes such a path on unexpanded. This is only a label, so it must
    not end the supervision of every tab.
    """
    try:
        return Path(configured).expanduser()
    except RuntimeError:
        return Path(configured)


def _profile_name(home: Path, provider: str) -> str:
    """``<provider>`` for the default home, ``<provider>-<suffix>`` for
    ``~/.<provider>-<suffix>``, otherwise ``<provider>-profile``."""
    name = home.name
    if name == f".{provider}":
        return provider
    if name.startswith(f".{provider}-") and _PROFILE.fullmatch(name):
        return f"{provider}-{name.removeprefix(f'.{provider}-')}"
    return f"{provider}-profile"


def session_profile(provider: str, pid: int) -> str:
    """The profile a provider process was started with, without any account read.

    It costs one ``/proc/<pid>/environ`` read, so even the headless service can
    show it. A shell alias such as ``claude-dmo`` is gone once Zsh expands it;
    the ``CLAUDE_CONFIG_DIR``/``CODEX_HOME`` it sets is what remains.
    """
    if provider == "codex":
        return _profile_name(_profile_home(pid, "CODEX_HOME", ".codex"), "codex")
    if provider == "claude":
        return _profile_name(_profile_home(pid, "CLAUDE_CONFIG_DIR", ".claude"), "claude")
    return provider


#: Resolved Claude accounts, keyed by config home. Memory only, for the life of
#: one run: the CLI is spawned once per profile rather than once per session.
_CLAUDE_ACCOUNTS: dict[str, SessionAccount] = {}
#: When a profile's lookup last failed (monotonic). A failure is transient, so
#: it is retried, but not by every tab of that profile in the same scan.
_CLAUDE_FAILURES: dict[str, float] = {}
_CLAUDE_FAILURE_BACKOFF_SECONDS = 60.0


def claude_session_account(pid: int) -> SessionAccount:
    """Resolve the Claude config home, profile label, and email for one process.

    Claude Code picks its login from ``CLAUDE_CONFIG_DIR``, so two sessions on
    one machine can be signed in to different accounts. That variable has to be
    read from the target process: asking the supervisor's own ``claude`` which
    account it uses answers a different question and labels every session with
    whichever profile the watcher happened to inherit.

    A session without the variable is asked about without it too: Claude Code
    keeps its default login in ``~/.claude.json`` and, given an explicit
    ``CLAUDE_CONFIG_DIR=~/.claude``, reads ``~/.claude/.claude.json`` instead
    and reports no account (observed live with Claude Code 2.1.336).
    """
    configured = _process_environment_value(pid, "CLAUDE_CONFIG_DIR")
    home = _configured_home(configured) if configured else Path.home() / ".claude"
    key = str(home) if configured else ""
    cached = _CLAUDE_ACCOUNTS.get(key)
    if cached is not None:
        return cached
    profile = _profile_name(home, "claude")
    failed_at = _CLAUDE_FAILURES.get(key)
    if failed_at is not None and time.monotonic() - failed_at < _CLAUDE_FAILURE_BACKOFF_SECONDS:
        # Several tabs of one profile ask together when a dashboard attaches;
        # one failed CLI call answers for all of them, so a scan stalls at
        # most one timeout per profile instead of one per tab.
        return SessionAccount(profile, "unavailable")
    email = claude_email(config_dir=home if configured else None, default=not configured)
    # Only a resolved account is remembered. The CLI reaches the network, so a
    # timeout is a transient answer, and caching it would pin the profile to
    # "unavailable" for the rest of the run instead of retrying on the next
    # selection or rediscovery.
    if email is None:
        _CLAUDE_FAILURES[key] = time.monotonic()
        return SessionAccount(profile, "unavailable")
    _CLAUDE_FAILURES.pop(key, None)
    account = SessionAccount(profile, email)
    _CLAUDE_ACCOUNTS[key] = account
    return account


def session_account(provider: str, pid: int) -> SessionAccount:
    """Return a per-process display identity without logging or persistence."""
    if provider == "codex":
        return codex_session_account(pid)
    if provider == "claude":
        return claude_session_account(pid)
    return SessionAccount(provider, "unavailable")


def _claude_executable() -> str | None:
    """``claude`` on PATH, else the native installer's ``~/.local/bin/claude``.

    A systemd user service usually runs without ``~/.local/bin`` on its PATH.
    """
    found = shutil.which("claude")
    if found is not None:
        return found
    installed = Path.home() / ".local" / "bin" / "claude"
    return str(installed) if installed.is_file() and os.access(installed, os.X_OK) else None


def claude_email(*, config_dir: Path | None = None, default: bool = False) -> str | None:
    """Ask Claude Code for one profile's authenticated email via its public CLI.

    ``config_dir`` selects the profile to ask about; ``default`` asks about the
    login Claude uses with no ``CLAUDE_CONFIG_DIR`` at all; omitting both asks
    about whichever profile this process would itself use.
    """
    executable = _claude_executable()
    if executable is None:
        return None
    environment = dict(os.environ)
    if config_dir is not None:
        environment["CLAUDE_CONFIG_DIR"] = str(config_dir)
    elif default:
        environment.pop("CLAUDE_CONFIG_DIR", None)
    try:
        completed = subprocess.run(
            [executable, "auth", "status", "--json"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=_AUTH_TIMEOUT_SECONDS,
            check=False,
            env=environment,
        )
        document = json.loads(completed.stdout) if completed.returncode == 0 else None
    except OSError, subprocess.TimeoutExpired, ValueError:  # undecodable or not JSON
        return None
    if not isinstance(document, dict) or document.get("loggedIn") is not True:
        return None
    return _valid_email(document.get("email"))
