# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Layered configuration: defaults < config file < environment < CLI.

The v0 file format from the vision is a plain ``KEY=VALUE`` file, which is
readable by both this tool and by shell. It is parsed as data, never executed -
sourcing a config file would hand arbitrary code execution to anything that can
write it, which is not a trade worth making for a tool whose whole job is to
type into terminals.
"""

import math
import os
import re
import stat
from dataclasses import dataclass, fields, replace
from enum import StrEnum
from pathlib import Path

APP_NAME = "agent-while-true"

_DURATION_RE = re.compile(r"^(?P<value>\d+(?:\.\d+)?)(?P<unit>ms|s|m|h)?$", re.IGNORECASE)
_UNIT_SECONDS = {"ms": 0.001, "s": 1.0, "m": 60.0, "h": 3600.0}
_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"0", "false", "no", "off"}
_ENV_PREFIX = "AGENT_WHILE_TRUE_"


class ConfigError(ValueError):
    """The configuration could not be understood.

    Raised rather than silently defaulted: a misspelled ``RESET_GRACE`` that
    quietly becomes 60 seconds is exactly the kind of surprise this tool cannot
    afford.
    """


class Mode(StrEnum):
    """How much the supervisor is allowed to do."""

    OBSERVE = "observe"
    ASK = "ask"
    AUTO = "auto"

    @property
    def may_send_input(self) -> bool:
        return self is not Mode.OBSERVE


def parse_duration(text: str, *, field_name: str = "duration") -> float:
    """Parse ``60``, ``60s``, ``90s``, ``2m`` or ``1h`` into seconds."""
    match = _DURATION_RE.match(text.strip())
    if match is None:
        raise ConfigError(f"{field_name}: cannot parse duration {text!r}")
    return float(match.group("value")) * _UNIT_SECONDS[(match.group("unit") or "s").lower()]


def parse_bool(text: str, *, field_name: str = "flag") -> bool:
    lowered = text.strip().lower()
    if lowered in _TRUE:
        return True
    if lowered in _FALSE:
        return False
    raise ConfigError(f"{field_name}: cannot parse boolean {text!r}")


def _xdg_base(env_var: str) -> Path | None:
    """The directory an XDG variable names; the specification ignores a relative one.

    It would also depend on the start directory, see :func:`_coerce_path`.
    """
    base = Path(os.environ.get(env_var, ""))
    return base if base.is_absolute() else None


def xdg_dir(env_var: str, default_relative: str) -> Path:
    return (_xdg_base(env_var) or Path.home() / default_relative) / APP_NAME


def default_state_dir() -> Path:
    return xdg_dir("XDG_STATE_HOME", ".local/state")


def default_config_path() -> Path:
    return xdg_dir("XDG_CONFIG_HOME", ".config") / "config"


def default_runtime_dir() -> Path:
    runtime = _xdg_base("XDG_RUNTIME_DIR")
    # Falling back to the state directory keeps the lock working on systems
    # without a runtime dir; it is still under the user's own home.
    return runtime / APP_NAME if runtime else default_state_dir()


@dataclass(frozen=True, slots=True)
class Policy:
    """What classes of action are permitted, independently of the mode.

    Paid capacity and model changes are human-only, not configurable automation.
    """

    resume_after_reset: bool = True
    auto_accept_model_downgrade: bool = False
    auto_use_paid_credits: bool = False
    auto_buy_credits: bool = False
    auto_consume_reset_credit: bool = False
    #: Select Claude's exact non-paid "wait here, then continue automatically"
    #: menu item while the provider confirms the session window is exhausted.
    allow_claude_auto_wait: bool = True
    #: Claude's resume is a bare Enter on an explicit "press enter to continue"
    #: affordance. Codex has no such affordance: resuming means typing text into
    #: the composer, which is strictly more dangerous, so it stays opt-in.
    allow_codex_auto_resume: bool = False
    #: Full-auto only: type "continue" into Claude's exact window-limit
    #: composer on a bounded backoff after the printed reset, even while quota
    #: is stale or unknown. Paid, credit, admin and model choices stay manual.
    allow_claude_timed_resume: bool = True
    #: Retry only the tested same-model capacity error in full-auto, with
    #: fresh available quota; never choose another model or paid capacity.
    allow_codex_capacity_retry: bool = True
    #: Full-auto only: on Codex's exact rate-limit model-switch dialog choose
    #: "Keep current model" (maintainer request 2026-11-11), so the limit's
    #: timed continuation can run. Never the switch, never "never show again".
    allow_keep_current_model: bool = True

    def __post_init__(self) -> None:
        # Keep false legacy keys readable, but never advertise a working opt-in
        # for actions the supervisor must leave to the human operator.
        for name in (
            "auto_accept_model_downgrade",
            "auto_use_paid_credits",
            "auto_buy_credits",
            "auto_consume_reset_credit",
        ):
            if getattr(self, name):
                raise ConfigError(f"{name.upper()} is human-only and must remain false")


@dataclass(frozen=True, slots=True)
class Config:
    """The effective configuration for one run."""

    mode: Mode = Mode.ASK
    scan_interval: float = 0.5
    usage_poll_interval: float = 60.0
    status_poll_interval: float = 1.0
    #: How often the public provider status APIs are actually requested.
    #: Deliberately much coarser than the display refresh: an incident page
    #: does not change every second, and one instance polling at the display
    #: interval sends tens of thousands of requests per provider per day.
    service_status_interval: float = 300.0
    reset_grace: float = 60.0
    max_resume_attempts: int = 3
    retry_delays: tuple[float, ...] = (5.0, 30.0, 60.0)
    retry_schedule: tuple[float, ...] = (60, 120, 300, 600, 900, 1800, 1800, 3600, 3600, 3600, 3600)
    visible_lines: int = 40
    log_file: Path | None = None
    state_dir: Path | None = None
    runtime_dir: Path | None = None
    allow_root: bool = False
    use_fzf: bool = True
    #: Full auto starts with the auto-yes switch on (maintainer request
    #: 2026-11-20), so a background service answers exact permission prompts
    #: without a dashboard. The y key still turns it off for the running
    #: watcher; false here starts every watcher with it off.
    auto_yes_at_start: bool = True
    policy: Policy = Policy()

    def __post_init__(self) -> None:
        if not 1 <= len(self.retry_schedule) <= 32 or any(
            type(delay) not in {int, float} or not math.isfinite(delay) or not 1 <= delay <= 86400
            for delay in self.retry_schedule
        ):
            raise ConfigError("RETRY_SCHEDULE needs 1-32 finite delays between 1s and 24h")
        # retry_delay() indexes this tuple directly, so an empty one is not a
        # degenerate schedule but an IndexError on the first failed verification.
        if not 1 <= len(self.retry_delays) <= 32 or any(
            type(delay) not in {int, float} or not math.isfinite(delay) or not 0 <= delay <= 86400
            for delay in self.retry_delays
        ):
            raise ConfigError("RETRY_DELAYS needs 1-32 finite delays between 0s and 24h")
        if type(self.max_resume_attempts) is not int or not 0 <= self.max_resume_attempts <= 1000:
            raise ConfigError("MAX_RESUME_ATTEMPTS needs a whole number between 0 and 1000")
        # The health monitor floors its wait at one second, so a zero or negative
        # value here would quietly restore once-a-second polling of both public
        # status APIs rather than doing what it appears to say.
        if (
            type(self.service_status_interval) not in {int, float}
            or not math.isfinite(self.service_status_interval)
            or not 1 <= self.service_status_interval <= 86400
        ):
            raise ConfigError("SERVICE_STATUS_INTERVAL needs a period between 1s and 24h")
        # It is added to a reset time, which overflows for an absurd period.
        if (
            type(self.reset_grace) not in {int, float}
            or not math.isfinite(self.reset_grace)
            or not 0 <= self.reset_grace <= 86400
        ):
            raise ConfigError("RESET_GRACE needs a period between 0s and 24h")
        # The count slices the end of the screen: zero would keep all of it and a
        # negative one everything but the top, so old prompts would be read too.
        if type(self.visible_lines) is not int or not 1 <= self.visible_lines <= 1000:
            raise ConfigError("VISIBLE_LINES needs a whole number between 1 and 1000")

    @property
    def starts_auto_yes(self) -> bool:
        """Whether this configuration begins with auto-yes on: full auto, by config."""
        return self.mode is Mode.AUTO and self.auto_yes_at_start

    def resolved_state_dir(self) -> Path:
        return self.state_dir or default_state_dir()

    def resolved_runtime_dir(self) -> Path:
        return self.runtime_dir or default_runtime_dir()

    def resolved_log_file(self) -> Path:
        return self.log_file or (self.resolved_state_dir() / f"{APP_NAME}.log")

    def retry_delay(self, attempt: int) -> float:
        """Delay before ``attempt`` (1-based), clamped to the last entry."""
        if attempt <= 0:
            return 0.0
        index = min(attempt, len(self.retry_delays)) - 1
        return self.retry_delays[index]


#: Config-file / environment key -> (target attribute, parser). The policy keys
#: are addressed with a ``policy.`` prefix in the mapping and unpacked below.
_KEYS: dict[str, tuple[str, str]] = {
    "MODE": ("mode", "mode"),
    "SCAN_INTERVAL": ("scan_interval", "duration"),
    "USAGE_POLL_INTERVAL": ("usage_poll_interval", "duration"),
    "STATUS_POLL_INTERVAL": ("status_poll_interval", "duration"),
    "SERVICE_STATUS_INTERVAL": ("service_status_interval", "duration"),
    "RESET_GRACE": ("reset_grace", "duration"),
    "MAX_RESUME_ATTEMPTS": ("max_resume_attempts", "int"),
    "RETRY_DELAYS": ("retry_delays", "durations"),
    "RETRY_SCHEDULE": ("retry_schedule", "durations"),
    "VISIBLE_LINES": ("visible_lines", "int"),
    "LOG_FILE": ("log_file", "path"),
    "STATE_DIR": ("state_dir", "path"),
    "RUNTIME_DIR": ("runtime_dir", "path"),
    "ALLOW_ROOT": ("allow_root", "bool"),
    "USE_FZF": ("use_fzf", "bool"),
    "AUTO_YES_AT_START": ("auto_yes_at_start", "bool"),
    "RESUME_AFTER_RESET": ("policy.resume_after_reset", "bool"),
    "AUTO_ACCEPT_MODEL_DOWNGRADE": ("policy.auto_accept_model_downgrade", "bool"),
    "AUTO_USE_PAID_CREDITS": ("policy.auto_use_paid_credits", "bool"),
    "AUTO_BUY_CREDITS": ("policy.auto_buy_credits", "bool"),
    "AUTO_CONSUME_RESET_CREDIT": ("policy.auto_consume_reset_credit", "bool"),
    "ALLOW_CLAUDE_AUTO_WAIT": ("policy.allow_claude_auto_wait", "bool"),
    "ALLOW_CODEX_AUTO_RESUME": ("policy.allow_codex_auto_resume", "bool"),
    "ALLOW_CLAUDE_TIMED_RESUME": ("policy.allow_claude_timed_resume", "bool"),
    "ALLOW_CODEX_CAPACITY_RETRY": ("policy.allow_codex_capacity_retry", "bool"),
    "ALLOW_KEEP_CURRENT_MODEL": ("policy.allow_keep_current_model", "bool"),
}


def _coerce_path(raw: str, key: str) -> Path:
    """Expand a path setting and refuse one that would depend on the start directory.

    ``Path("")`` is the current directory. Two processes started in different
    places would then each hold their own "single instance" lock and attempt
    budgets, and could both type into one session.
    """
    expanded = os.path.expandvars(raw.strip())
    if not expanded:
        needed = "a path" if key == "LOG_FILE" else "an absolute path"
        raise ConfigError(f"{key}: needs {needed}, got {raw!r}")
    try:
        path = Path(expanded).expanduser()
    except RuntimeError as exc:
        raise ConfigError(f"{key}: cannot find the home directory in {raw!r}") from exc
    if key != "LOG_FILE" and not path.is_absolute():
        raise ConfigError(f"{key}: needs an absolute path, got {raw!r}")
    return path


def _coerce(kind: str, raw: str, key: str) -> float | tuple[float, ...] | bool | int | Path | Mode:
    if kind == "duration":
        return parse_duration(raw, field_name=key)
    if kind == "durations":
        return tuple(parse_duration(part, field_name=key) for part in raw.replace(",", " ").split())
    if kind == "bool":
        return parse_bool(raw, field_name=key)
    if kind == "int":
        try:
            return int(raw.strip())
        except ValueError as exc:
            raise ConfigError(f"{key}: cannot parse integer {raw!r}") from exc
    if kind == "path":
        return _coerce_path(raw, key)
    if kind == "mode":
        try:
            return Mode(raw.strip().lower())
        except ValueError as exc:
            raise ConfigError(f"{key}: unknown mode {raw!r}") from exc
    raise ConfigError(f"{key}: unsupported value kind {kind!r}")  # pragma: no cover


def _strip_quotes(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
        return value[1:-1]
    return value


def parse_config_text(text: str) -> dict[str, str]:
    """Parse ``KEY=VALUE`` lines. Comments and blank lines are ignored."""
    values: dict[str, str] = {}
    for number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if "=" not in stripped:
            raise ConfigError(f"config line {number}: expected KEY=VALUE, got {line!r}")
        key, _, value = stripped.partition("=")
        values[key.strip().upper()] = _strip_quotes(value)
    return values


def _apply(config: Config, values: dict[str, str], source: str) -> Config:
    updates: dict[str, object] = {}
    policy_updates: dict[str, object] = {}
    for key, raw in values.items():
        target = _KEYS.get(key)
        if target is None:
            raise ConfigError(f"{source}: unknown setting {key!r}")
        attribute, kind = target
        coerced = _coerce(kind, raw, key)
        if attribute.startswith("policy."):
            policy_updates[attribute.removeprefix("policy.")] = coerced
        else:
            updates[attribute] = coerced
    if policy_updates:
        updates["policy"] = replace(config.policy, **policy_updates)  # type: ignore[arg-type]
    return replace(config, **updates)  # type: ignore[arg-type]


def from_environ(environ: dict[str, str] | None = None) -> dict[str, str]:
    """Collect the ``AGENT_WHILE_TRUE_*`` variables that name a known setting.

    Bare names such as ``RESET_GRACE`` work only in the configuration file, so an
    unrelated ``MODE`` in the environment cannot reconfigure the supervisor.
    """
    env = os.environ if environ is None else environ
    collected: dict[str, str] = {}
    for key, value in env.items():
        if key.startswith(_ENV_PREFIX):
            bare = key.removeprefix(_ENV_PREFIX)
            if bare in _KEYS:
                collected[bare] = value
    return collected


def _read_config_file(path: Path) -> str | None:
    """Return the file's text, or None only when there is no such file.

    One that is there but unusable is an error: the defaults instead would drop
    every opt-out it holds.
    """
    try:
        path.lstat()
    except FileNotFoundError:
        for parent in path.parents:
            if parent.is_symlink() and not parent.exists():
                raise ConfigError(f"{path}: {parent} is a dangling link") from None
        return None
    except OSError as exc:
        raise ConfigError(f"{path}: {exc.strerror}") from exc
    try:
        if not stat.S_ISREG(path.stat().st_mode):
            raise ConfigError(f"{path}: not a regular file")
        return path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"{path}: {exc.strerror}") from exc
    except UnicodeDecodeError as exc:
        raise ConfigError(f"{path}: not UTF-8 text") from exc


def load(
    *,
    config_path: Path | None = None,
    environ: dict[str, str] | None = None,
    overrides: dict[str, str] | None = None,
) -> Config:
    """Build the effective configuration.

    Precedence, lowest to highest: dataclass defaults, the config file, the
    ``AGENT_WHILE_TRUE_*`` environment, then explicit CLI overrides.
    """
    config = Config()
    path = config_path or default_config_path()
    text = _read_config_file(path)
    if text is not None:
        config = _apply(config, parse_config_text(text), str(path))
    config = _apply(config, from_environ(environ), "environment")
    if overrides:
        config = _apply(config, {k.upper(): v for k, v in overrides.items()}, "command line")
    return config


def describe(config: Config) -> list[tuple[str, str]]:
    """Flatten the configuration for ``agent-while-true config``."""
    rows: list[tuple[str, str]] = []
    for spec in fields(Config):
        if spec.name == "policy":
            continue
        rows.append((spec.name, str(getattr(config, spec.name))))
    for spec in fields(Policy):
        rows.append((f"policy.{spec.name}", str(getattr(config.policy, spec.name))))
    rows.append(("resolved_log_file", str(config.resolved_log_file())))
    rows.append(("resolved_state_dir", str(config.resolved_state_dir())))
    rows.append(("resolved_runtime_dir", str(config.resolved_runtime_dir())))
    return rows
