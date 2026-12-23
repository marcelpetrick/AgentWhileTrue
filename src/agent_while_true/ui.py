# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Rendering for the running watcher.

Plain text, no curses. Optional ANSI styling is applied as complete themed
panels, while plain output stays pipe-able, greppable and readable in tests.
"""

import math
import re
import unicodedata
from collections.abc import Iterable, Sequence
from datetime import datetime

from agent_while_true.activity import RunActivity
from agent_while_true.config import Config, Mode
from agent_while_true.event_display import describe_event, explain_reason
from agent_while_true.fsm import SupervisedSession
from agent_while_true.quota import Availability, QuotaSnapshot
from agent_while_true.service_health import HealthState, ProviderHealth
from agent_while_true.states import SessionState
from agent_while_true.version import __version__

CLEAR_SCREEN = "\x1b[H\x1b[2J"
HIDE_CURSOR = "\x1b[?25l"
SHOW_CURSOR = "\x1b[?25h"

_DARK = {
    "surface": "\x1b[38;5;252;48;5;235m",
    "structure": "\x1b[1;38;5;45;48;5;235m",
    "header": "\x1b[1;38;5;16;48;5;45m",
    "text": "\x1b[38;5;252;48;5;235m",
    "accent": "\x1b[1;38;5;51;48;5;235m",
    "healthy": "\x1b[1;38;5;48;48;5;235m",
    "warning": "\x1b[1;38;5;220;48;5;235m",
    "danger": "\x1b[1;38;5;203;48;5;235m",
    "claude": "\x1b[1;38;5;213;48;5;235m",
    "codex": "\x1b[1;38;5;75;48;5;235m",
    "dim": "\x1b[38;5;245;48;5;235m",
}
_VIVID = {
    "surface": "\x1b[38;5;231;48;5;17m",
    "structure": "\x1b[1;38;5;51;48;5;17m",
    "header": "\x1b[1;38;5;16;48;5;201m",
    "text": "\x1b[38;5;231;48;5;17m",
    "accent": "\x1b[1;38;5;226;48;5;17m",
    "healthy": "\x1b[1;38;5;48;48;5;17m",
    "warning": "\x1b[1;38;5;214;48;5;17m",
    "danger": "\x1b[1;38;5;196;48;5;17m",
    "claude": "\x1b[1;38;5;213;48;5;17m",
    "codex": "\x1b[1;38;5;81;48;5;17m",
    "dim": "\x1b[38;5;153;48;5;17m",
}
_CGA = {
    "surface": "\x1b[37;40m",
    "structure": "\x1b[1;96;40m",
    "header": "\x1b[1;97;45m",
    "text": "\x1b[97;40m",
    "accent": "\x1b[1;95;40m",
    "healthy": "\x1b[1;96;40m",
    "warning": "\x1b[1;97;44m",
    "danger": "\x1b[1;97;45m",
    "claude": "\x1b[1;95;40m",
    "codex": "\x1b[1;96;40m",
    "dim": "\x1b[37;40m",
}
_AMBER = {
    "surface": "\x1b[38;5;223;48;5;52m",
    "structure": "\x1b[1;38;5;214;48;5;52m",
    "header": "\x1b[1;38;5;52;48;5;214m",
    "text": "\x1b[38;5;223;48;5;52m",
    "accent": "\x1b[1;38;5;228;48;5;52m",
    "healthy": "\x1b[1;38;5;220;48;5;52m",
    "warning": "\x1b[1;38;5;208;48;5;52m",
    "danger": "\x1b[1;38;5;196;48;5;52m",
    "claude": "\x1b[1;38;5;215;48;5;52m",
    "codex": "\x1b[1;38;5;221;48;5;52m",
    "dim": "\x1b[38;5;172;48;5;52m",
}
_PALETTES = {"dark": _DARK, "vivid": _VIVID, "cga": _CGA, "amber": _AMBER}
_RESET = "\x1b[0m"

_HEADERS = (
    "ID",
    "TYPE",
    "PROFILE",
    "ACCOUNT",
    "STATE",
    "PROMPT RESET",
    "5H USED/IN",
    "WEEK USED/IN",
    "QUOTA",
    "QUOTA RESET",
    "PID",
    "SESSION",
)
_WIDTHS = (3, 7, 10, 20, 18, 12, 16, 16, 10, 12, 7, 0)
#: Controls, and the two separators at which str.splitlines() also breaks a row.
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]")
_ESCAPE_RE = re.compile(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b\[[0-?]*[ -/]*[@-~]")


def safe_text(value: object) -> str:
    """Remove controls, line separators and undecodable bytes before text is displayed.

    A file name that is not UTF-8 reaches Python as lone surrogates, which a
    UTF-8 terminal stream refuses to write.
    """
    text = str(value).encode("utf-8", errors="replace").decode("utf-8")
    return _CONTROL_RE.sub("", _ESCAPE_RE.sub("", text))


def _cell_width(value: str) -> int:
    if value.isascii():
        return len(value)
    return sum(
        0 if unicodedata.combining(char) else 2 if unicodedata.east_asian_width(char) in "WF" else 1
        for char in value
    )


def _fit(value: object, width: int) -> str:
    text = safe_text(value)
    if width <= 0:
        return ""
    if text.isascii():
        return text[:width].ljust(width)
    result: list[str] = []
    used = 0
    for char in text:
        char_width = (
            0
            if unicodedata.combining(char)
            else 2
            if unicodedata.east_asian_width(char) in "WF"
            else 1
        )
        if used + char_width > width:
            break
        result.append(char)
        used += char_width
    return "".join(result) + " " * (width - used)


def _wrap(value: object, width: int) -> list[str]:
    """Wrap in one pass, including fields wider than the complete terminal."""
    text = safe_text(value)
    if width <= 0:
        return [""]
    if not text:
        return [""]
    if text.isascii():
        return [text[start : start + width] for start in range(0, len(text), width)]
    lines: list[str] = []
    chars: list[str] = []
    used = 0
    for char in text:
        cells = (
            0
            if unicodedata.combining(char)
            else 2
            if unicodedata.east_asian_width(char) in "WF"
            else 1
        )
        if cells > width:
            char, cells = "?", 1
        if used + cells > width:
            lines.append("".join(chars))
            chars, used = [], 0
        chars.append(char)
        used += cells
    # Non-empty text always leaves its last character here.
    lines.append("".join(chars))
    return lines


#: Both reset columns count hours below two days and whole days from there, so
#: "47h" and "2d" never appear side by side for nearly the same moment.
_DAYS_FROM_SECONDS = 48 * 60 * 60


def format_reset(reset_at: datetime | None, now: datetime) -> str:
    """Render a reset instant as a local wall-clock time, or a relative hint.

    Beyond a day out, a bare clock time is misleading, so the day count is
    shown instead.
    """
    if reset_at is None:
        return "-"
    seconds = (reset_at - now).total_seconds()
    if seconds < 0:
        return "due"
    if seconds >= _DAYS_FROM_SECONDS:
        return f"+{math.ceil(seconds / (24 * 60 * 60))}d"
    if seconds >= 24 * 60 * 60:
        # A clock time a day or more ahead would read as today.
        return f"+{math.ceil(seconds / (60 * 60))}h"
    return reset_at.astimezone().strftime("%H:%M")


def format_reset_in(reset_at: datetime | None, now: datetime) -> str:
    """Render a compact conservative countdown in hours or days."""
    if reset_at is None:
        return "-"
    seconds = (reset_at - now).total_seconds()
    if seconds <= 0:
        return "due"
    if seconds < _DAYS_FROM_SECONDS:
        return f"{math.ceil(seconds / (60 * 60))}h"
    return f"{math.ceil(seconds / (24 * 60 * 60))}d"


def _row(values: Sequence[str]) -> str:
    parts = []
    for value, width in zip(values, _WIDTHS, strict=True):
        parts.append(safe_text(value) if width == 0 else _fit(value, width))
    return " ".join(parts).rstrip()


def _paint(text: str, role: str, *, color: bool, theme: str) -> str:
    if not color or theme == "plain":
        return text
    palette = _PALETTES.get(theme, _DARK)
    return f"{palette[role]}{text}{_RESET}"


#: Which palette role colours each part of the whip animation, so a crack
#: repaints the whole screen in the dashboard's own colours.
_WHIP_ROLES = {
    "blank": "surface",
    "handle": "warning",
    "lash": "text",
    "burst": "danger",
    "art": "accent",
}
#: CGA's warning and danger roles carry blue and magenta backgrounds, which
#: would paint the grip and the spark as blocks; its bright cyan keeps both on
#: the black screen, next to the magenta CRACK.
_WHIP_THEME_ROLES = {"cga": {"handle": "structure", "burst": "healthy"}}


def whip_role(theme: str, part: str) -> str:
    """The palette role that colours ``part`` of the whip in ``theme``."""
    return _WHIP_THEME_ROLES.get(theme, {}).get(part) or _WHIP_ROLES.get(part, "text")


def paint_whip_frame(rows: Sequence[Sequence[tuple[str, str]]], *, color: bool, theme: str) -> str:
    """Colour one whip frame's ``(text, part)`` rows with the dashboard theme.

    The plain theme and colourless output return the bare ASCII, trailing
    blanks trimmed, exactly as the uncoloured frames.
    """
    if not color or theme == "plain":
        return "\n".join("".join(text for text, _ in row).rstrip() for row in rows)
    return "\n".join(
        "".join(_paint(text, whip_role(theme, part), color=True, theme=theme) for text, part in row)
        for row in rows
    )


def _panel_line(text: str, width: int, role: str, *, color: bool, theme: str) -> str:
    """Pad and frame one line so the theme covers the complete panel."""
    if width < 5:
        return _paint(_fit(text, width), role, color=color, theme=theme)
    inner = max(1, width - 4)
    content = _fit(text, inner)
    plain = f"│ {content} │"
    return _paint(plain, role, color=color, theme=theme)


def _styled_row(
    values: Sequence[str], roles: Sequence[str], width: int, *, color: bool, theme: str
) -> str:
    """Render semantic cells on the theme surface inside a panel border."""
    if not color or theme == "plain":
        return _panel_line(_row(values), width, "surface", color=False, theme=theme)
    cells = []
    fixed_width = sum(_WIDTHS[:-1]) + len(_WIDTHS) - 1
    final_width = max(1, width - fixed_width - 4)
    for index, (value, cell_width, role) in enumerate(zip(values, _WIDTHS, roles, strict=True)):
        target_width = final_width if index == len(_WIDTHS) - 1 else cell_width
        content = _fit(value, target_width)
        cells.append(_paint(content, role, color=True, theme=theme))
        if index != len(_WIDTHS) - 1:
            cells.append(_paint(" ", "surface", color=True, theme=theme))
    border = _paint("│ ", "structure", color=True, theme=theme)
    return border + "".join(cells) + _paint(" │", "structure", color=True, theme=theme)


def _rule(title: str, width: int, *, color: bool, theme: str) -> str:
    prefix = f"┌─ {title} "
    prefix = safe_text(prefix)
    plain = prefix + "─" * max(1, width - _cell_width(prefix) - 1) + "┐"
    plain = _fit(plain, width)
    return _paint(plain, "structure", color=color, theme=theme)


def _state_role(value: str) -> str:
    if value in {"ACTIVE", "AVAILABLE", "READY_TO_RESUME", "ONLINE"}:
        return "healthy"
    if value in {"PROCESS_GONE", "EXHAUSTED", "OUTAGE"}:
        return "danger"
    return "warning"


def _usage_role(snapshot: QuotaSnapshot, scope: str) -> str:
    window = next((item for item in snapshot.windows if item.scope == scope), None)
    if window is None:
        return "dim"
    if window.used_percent >= 100:
        return "danger"
    if window.used_percent >= 75:
        return "warning"
    return "healthy"


def quota_state(snapshot: QuotaSnapshot, now: datetime) -> str:
    """Render availability without presenting stale data as authoritative."""
    if snapshot.availability is not Availability.UNKNOWN and snapshot.is_stale(now):
        return "STALE"
    return snapshot.availability.value


def quota_meter(snapshot: QuotaSnapshot, scope: str) -> str:
    """Render a compact btop-style meter containing only used percentage."""
    window = next((item for item in snapshot.windows if item.scope == scope), None)
    if window is None:
        return "-"
    used = max(0, min(100, round(window.used_percent)))
    filled = min(5, round(used / 20))
    return f"[{'█' * filled}{'░' * (5 - filled)}] {used:>3}%"


def quota_meter_with_reset(snapshot: QuotaSnapshot, scope: str, now: datetime) -> str:
    """Combine one quota meter with its own compact reset countdown."""
    window = next((item for item in snapshot.windows if item.scope == scope), None)
    if window is None:
        return "-"
    return f"{quota_meter(snapshot, scope)} {format_reset_in(window.resets_at, now)}"


def _health_age(health: ProviderHealth, now: datetime) -> str:
    if health.checked_at is None:
        return "never"
    seconds = max(0, round((now - health.checked_at).total_seconds()))
    return f"{seconds}s ago"


def _aged_health(health: ProviderHealth, now: datetime, max_age: float) -> tuple[HealthState, str]:
    """The state and detail still worth showing: an old answer is no answer."""
    if health.checked_at is not None and (now - health.checked_at).total_seconds() > max_age:
        return HealthState.UNKNOWN, "stale-status"
    return health.state, health.detail


def _health_text(health: ProviderHealth, now: datetime, max_age: float) -> str:
    state, detail = _aged_health(health, now, max_age)
    suffix = f"; {detail}" if state is not HealthState.ONLINE and detail else ""
    return f"{state.value} ({_health_age(health, now)}{suffix})"


def render_quota(snapshot: QuotaSnapshot, *, now: datetime, identity: str = "") -> str:
    """Render a provider snapshot for the ``quota`` query command."""
    lines = [
        f"{snapshot.provider.title()} {identity}".rstrip(),
        f"  availability: {quota_state(snapshot, now)}",
        f"  source:       {snapshot.source}",
    ]
    if snapshot.note:
        lines.append(f"  detail:       {snapshot.note}")
    if not snapshot.windows:
        lines.append("  windows:      no usable data")
    for window in snapshot.windows:
        reset = format_reset(window.resets_at, now)
        reset_in = format_reset_in(window.resets_at, now)
        lines.append(
            f"  {window.scope:<12} {window.used_percent:>6.1f}%  reset {reset} ({reset_in})"
        )
    return "\n".join(lines)


def redact_account_label(label: str) -> str:
    """Mask an account e-mail while retaining a recognizable profile label."""
    profile, separator, identity = label.rpartition(" · ")
    if "@" not in identity:
        return label
    local, _, domain = identity.partition("@")
    head, dot, suffix = domain.rpartition(".")
    masked_domain = f"{head[:1]}…{dot}{suffix}" if dot else f"{domain[:1]}…"
    masked = f"{local[:1]}…@{masked_domain}"
    return f"{profile}{separator}{masked}" if separator else masked


def redact_profile(profile: str) -> str:
    """``claude-dmo`` -> ``claude``: a profile suffix can name a company too."""
    provider, separator, _ = profile.partition("-")
    return provider if separator and provider in {"claude", "codex"} else profile


def account_columns(label: str, *, redact: bool = False) -> tuple[str, str]:
    """Split a display label into its ``PROFILE`` and ``ACCOUNT`` cells.

    A label is ``<profile> · <e-mail>`` once the account was looked up, the
    bare profile (``claude-dmo``) before, and ``unavailable`` when unknown.
    """
    profile, separator, account = label.rpartition(" · ")
    if not separator:
        profile, account = ("-", label) if label == "unavailable" else (label, "-")
    if not redact:
        return profile, account
    return redact_profile(profile), redact_account_label(account)


def session_details(
    session: SupervisedSession,
    now: datetime,
    interval: float,
    paused: bool = False,
    *,
    redact_accounts: bool = False,
    capacity_retry_status: str = "OFF",
) -> list[str]:
    """Explain cached evidence without evaluating policy or reading a terminal."""

    def age(moment: datetime | None) -> str:
        if moment is None:
            return "not observed"
        seconds = (now - moment).total_seconds()
        return "clock changed; recheck required" if seconds < 0 else f"{seconds:.0f}s ago"

    observation_age = (now - session.observed_at).total_seconds() if session.observed_at else None
    stale = observation_age is None or observation_age < 0 or observation_age > interval * 2
    scheduled = session.verify_after or session.next_check_at
    next_check = (
        scheduled.astimezone().isoformat(timespec="seconds")
        if scheduled
        else f"next scan (every {interval:g}s)"
    )
    profile, account = account_columns(session.account_label, redact=redact_accounts)
    presses = "twice" if session.approval_resent else "once"
    approval_detail = (
        f"exact permission menu; auto-yes pressed Enter {presses} and it stayed -"
        " answer it in its tab"
        if session.approval_exact and session.approval_stuck
        else "exact permission menu; auto-yes may answer it"
        if session.approval_exact
        else f"danger rule {session.approval_danger}; answer it in its tab"
        if session.approval_danger
        else "permission prompt of an untested shape; answer it in its tab"
    )
    return [
        f"Session: {session.provider_name} {session.identity.tty} PID {session.identity.pid}",
        f"Title: {session.display_title()}",
        f"Profile: {profile}",
        f"Account: {account}",
        f"Last decision: {explain_reason(session.last_reason) or 'not evaluated'} "
        f"({age(session.decision_at)})",
        f"Observation: {age(session.observed_at)}{'; STALE' if stale else ''}",
        f"Recognized state: {session.observed_state}",
        f"Patterns: {', '.join(session.matched_ids) or 'none'}",
        *(
            ["Approval: " + approval_detail, "Approval automation: " + session.approval_status]
            if session.observed_state == "APPROVAL_PENDING"
            else []
        ),
        "Model policy: stay with same model; model dialogs stay manual unless an exact stay "
        "choice is tested.",
        "Paid choices: human only; never selected by automation.",
        f"Capacity retry: {capacity_retry_status}; exact Codex capacity error only, "
        "fresh available quota, same model and bounded attempts required.",
        f"Quota: {quota_state(session.quota, now)}; source={session.quota.source}; "
        f"age={age(session.quota.observed_at)}",
        f"Quota detail: {session.quota.note or 'none'}",
        "Exhausted windows (last sample): "
        + (", ".join(sorted(session.quota.exhausted_scopes)) or "none reported"),
        f"Next check: {'paused' if paused else next_check}; continuation is not guaranteed",
        "Cached evidence only; every action requires fresh policy and identity checks.",
    ]


def _session_card(
    session: SupervisedSession,
    index: int,
    total: int,
    now: datetime,
    panel_width: int,
    *,
    color: bool,
    theme: str,
    redact_accounts: bool,
) -> list[str]:
    quota_value = quota_state(session.quota, now)
    fields = (
        ("ID", str(index)),
        ("TYPE", session.provider_name.title()),
        *zip(
            ("PROFILE", "ACCOUNT"),
            account_columns(session.account_label, redact=redact_accounts),
            strict=True,
        ),
        ("STATE", session.state.value),
        ("PROMPT RESET", format_reset(session.reset_at, now)),
        ("5H USED/IN", quota_meter_with_reset(session.quota, "session", now)),
        ("WEEK USED/IN", quota_meter_with_reset(session.quota, "weekly", now)),
        ("QUOTA", quota_value),
        ("QUOTA RESET", format_reset(session.quota.next_reset, now)),
        ("PID", str(session.identity.pid)),
        ("SESSION", session.display_title()),
    )
    lines = [
        _panel_line(f"SESSION {index}/{total}", panel_width, "header", color=color, theme=theme)
    ]
    inner = max(1, panel_width - 4)
    for label, value in fields:
        for part in _wrap(f"{label}: {value}", inner):
            lines.append(_panel_line(part, panel_width, "text", color=color, theme=theme))
    return lines


def clamp_scroll_offset(line_count: int, height: int | None, offset: int) -> int:
    """Normalize stored navigation after end-of-page jumps or a resize."""
    if height is None or line_count <= height:
        return 0
    return min(max(0, offset), max(0, line_count - max(3, height)))


def render_viewport(text: str, height: int | None, offset: int) -> str:
    return _viewport(text.splitlines(), height, offset)


def viewport_header_rows(height: int) -> int:
    """Keep title, mode, counters and controls pinned whenever they fit."""
    return 4 if height >= 6 else 3 if height >= 5 else 2 if height >= 4 else 1


def _viewport(lines: list[str], height: int | None, offset: int) -> str:
    if height is None:
        return "\n".join(lines)
    if height <= 0 or not lines:
        return ""
    if height == 1:
        return lines[-1]
    if height == 2:
        return "\n".join((lines[0], lines[-1]))
    header = lines[: viewport_header_rows(height)]
    footer = lines[-1]
    body = lines[len(header) : -1]
    visible = height - len(header) - 1
    start = clamp_scroll_offset(len(lines), height, offset)
    return "\n".join([*header, *body[start : start + visible], footer])


def render_status(
    sessions: Iterable[SupervisedSession],
    *,
    now: datetime,
    config: Config,
    last_event: str = "",
    refresh_interval: float | None = None,
    paused: bool = False,
    show_help: bool = False,
    color: bool = False,
    theme: str = "dark",
    width: int = 168,
    height: int | None = None,
    scroll_offset: int = 0,
    events: Sequence[str] = (),
    show_events: bool = True,
    history_length: int = 10,
    show_details: bool = False,
    detail_index: int = 0,
    service_health: dict[str, ProviderHealth] | None = None,
    redact_accounts: bool = False,
    whip_badge: str = "",
    auto_yes: bool = False,
    input_control: bool = True,
    activity: RunActivity | None = None,
) -> str:
    """Render the running watcher's status table."""
    listed = list(sessions)
    title = f"Agent While True {__version__}"
    panel_width = max(1, width)
    interval = refresh_interval if refresh_interval is not None else config.scan_interval
    pause_badge = " — PAUSED: press s to resume" if paused else ""
    whip_suffix = f" — {whip_badge}" if whip_badge else ""
    # "┌─ " before the title and at least " ─┐" after it.
    if paused and _cell_width(title + pause_badge + whip_suffix) + 6 > panel_width:
        # Too narrow for both: keep the whip counter whole and the word PAUSED;
        # the help lists s for resuming.
        pause_badge = " — PAUSED"
    mode_label = (
        "full-auto"
        if config.mode is Mode.AUTO and config.policy.allow_codex_auto_resume
        else config.mode.value
    )
    run_activity = activity or RunActivity()
    capacity = capacity_retry_state(config, paused=paused, input_control=input_control)
    compact_mode = f"{mode_label.upper()} PAUSED" if paused else f"mode={mode_label}"
    mode_line = (
        f"{compact_mode} approvals:{run_activity.approvals} waits:{run_activity.waits_armed}"
        if panel_width < 60
        else f"mode={mode_label}{' PAUSED' if paused else ''}   "
        f"watching {len(listed)} session(s)   theme={theme}   "
        f"accounts={'redacted' if redact_accounts else 'visible'}   "
        f"every {interval:g}s" + (f"   capacity retry: {capacity}" if panel_width >= 120 else "")
    )
    lines = [
        # The title rule is the one line no scroll position hides.
        _rule(
            title + pause_badge + whip_suffix,
            panel_width,
            color=color,
            theme=theme,
        ),
        _panel_line(
            mode_line,
            panel_width,
            "accent",
            color=color,
            theme=theme,
        ),
        _panel_line(
            run_activity.line(compact=panel_width < 160, narrow=panel_width < 60),
            panel_width,
            "healthy",
            color=color,
            theme=theme,
        ),
        _panel_line(
            _fitting_toggles(
                listed,
                config,
                panel_width - 4,
                auto_yes=auto_yes,
                paused=paused,
                input_control=input_control,
            )
            if panel_width >= 120
            else compact_toggles(
                config, auto_yes=auto_yes, paused=paused, input_control=input_control
            ),
            panel_width,
            "warning" if auto_yes else "accent",
            color=color,
            theme=theme,
        ),
    ]
    for part in _wrap(
        f"{now.astimezone().strftime('%Y-%m-%d %H:%M:%S')}  "
        "p hibernate  s suspend  w whip  y auto-yes  A auto-resume  + slower  - faster  "
        "e events  l history  r rescan  t theme  x redact  d details",
        max(1, panel_width - 4),
    ):
        lines.append(_panel_line(part, panel_width, "surface", color=color, theme=theme))
    if service_health:
        status_parts = []
        health_roles = []
        health_max_age = max(10.0, config.service_status_interval * 2)
        for provider, label in (("openai", "OpenAI"), ("anthropic", "Anthropic")):
            health = service_health.get(provider, ProviderHealth(provider, HealthState.UNKNOWN, ""))
            status_parts.append(f"{label}: {_health_text(health, now, health_max_age)}")
            aged_state, _ = _aged_health(health, now, health_max_age)
            health_roles.append(_state_role(aged_state.value))
        service_role = (
            "danger"
            if "danger" in health_roles
            else ("warning" if "warning" in health_roles else "healthy")
        )
        lines.extend(
            _panel_line(
                part,
                panel_width,
                service_role,
                color=color,
                theme=theme,
            )
            for part in _wrap("services=" + "   ".join(status_parts), max(1, panel_width - 4))
        )
    lines.extend(
        (
            _panel_line("", panel_width, "surface", color=color, theme=theme),
            _panel_line("SESSIONS", panel_width, "header", color=color, theme=theme),
        )
    )
    if panel_width < 168:
        for index, session in enumerate(listed, start=1):
            lines.extend(
                _session_card(
                    session,
                    index,
                    len(listed),
                    now,
                    panel_width,
                    color=color,
                    theme=theme,
                    redact_accounts=redact_accounts,
                )
            )
    if panel_width >= 168:
        lines.extend(
            (
                _styled_row(
                    _HEADERS,
                    ("header",) * len(_HEADERS),
                    panel_width,
                    color=color,
                    theme=theme,
                ),
                _panel_line(
                    "─" * (panel_width - 4),
                    panel_width,
                    "structure",
                    color=color,
                    theme=theme,
                ),
            )
        )
    for index, session in enumerate(listed, start=1):
        if panel_width < 168:
            break
        quota_value = quota_state(session.quota, now)
        values = (
            str(index),
            session.provider_name.title(),
            *account_columns(session.account_label, redact=redact_accounts),
            session.state.value,
            format_reset(session.reset_at, now),
            quota_meter_with_reset(session.quota, "session", now),
            quota_meter_with_reset(session.quota, "weekly", now),
            quota_value,
            format_reset(session.quota.next_reset, now),
            str(session.identity.pid),
            session.display_title(),
        )
        roles = (
            "accent",
            session.provider_name if session.provider_name in {"codex", "claude"} else "text",
            "text",
            "text",
            _state_role(session.state.value),
            "warning" if session.reset_at else "dim",
            _usage_role(session.quota, "session"),
            _usage_role(session.quota, "weekly"),
            _state_role(quota_value),
            "warning" if session.quota.next_reset else "dim",
            "dim",
            "text",
        )
        lines.append(_styled_row(values, roles, panel_width, color=color, theme=theme))
    if not listed:
        lines.append(
            _panel_line("(nothing selected)", panel_width, "dim", color=color, theme=theme)
        )
    lines.append(_panel_line("", panel_width, "surface", color=color, theme=theme))
    if show_details and listed:
        selected = detail_index % len(listed)
        lines.append(
            _panel_line(
                f"DETAIL {selected + 1}/{len(listed)} ([ / ] select; d hide)",
                panel_width,
                "header",
                color=color,
                theme=theme,
            )
        )
        for detail in session_details(
            listed[selected],
            now,
            interval,
            paused,
            redact_accounts=redact_accounts,
            capacity_retry_status=capacity,
        ):
            lines.extend(
                _panel_line(part, panel_width, "text", color=color, theme=theme)
                for part in _wrap(detail, max(1, panel_width - 4))
            )
    if last_event:
        lines.extend(
            _panel_line(part, panel_width, "accent", color=color, theme=theme)
            for part in _wrap(f"Last: {last_event}", max(1, panel_width - 4))
        )
    if show_events and events:
        lines.append(_panel_line("", panel_width, "surface", color=color, theme=theme))
        lines.append(
            _panel_line(
                f"HISTORY (last {history_length})",
                panel_width,
                "header",
                color=color,
                theme=theme,
            )
        )
        for event in events[-history_length:]:
            lines.extend(
                _panel_line(part, panel_width, "dim", color=color, theme=theme)
                for part in _wrap(describe_event(event), max(1, panel_width - 4))
            )
    if show_help:
        lines.extend(
            (
                _panel_line("", panel_width, "surface", color=color, theme=theme),
                _panel_line("KEYS", panel_width, "header", color=color, theme=theme),
                *(
                    _panel_line(part, panel_width, "text", color=color, theme=theme)
                    for item in (
                        "- / +   refresh faster / slower (0.25, 0.5, 1, 2, 3, 5, 10, 30, 60s)",
                        "A       toggle auto-resume on limit: observe <-> full-auto; "
                        "full-auto opts in Codex continuation",
                        "p       hibernate: tell every Claude/Codex tab to stop now; "
                        "skips only tabs showing a menu",
                        "s       suspend/resume watching; suspended means no terminal or "
                        "quota polling",
                        "r       rediscover Konsole sessions now",
                        "t       cycle dark, vivid, CGA, amber and plain themes",
                        "x       redact account e-mails and profile suffixes "
                        "(claude-dmo -> claude)",
                        "e       show/hide persisted action history",
                        "l       cycle history length: 5, 10, 20, 50",
                        "d       show/hide resume explanation; [ / ] previous/next session",
                        "w       crack the whip: one reminder to every Claude/Codex tab; busy "
                        "tabs get it once their input box is free; five cracks a minute",
                        "y       toggle auto-yes: answer the selected one-turn item on exact "
                        "Claude/Codex prompts; approves tool use except dangerous or "
                        "cut-off commands; on in full auto, not saved",
                        "j / k   scroll down/up; g / G jump to top/end",
                        "h / ?   close this help",
                        "q       quit cleanly",
                    )
                    for part in _wrap(item, max(1, panel_width - 4))
                ),
            )
        )
    hint = "p hibernate  s suspend  j/k scroll  g/G top/end  x redact  h help  q quit"
    if panel_width < 78:
        hint = "p hibernate  s suspend  j/k scroll  h help  q quit"
    if panel_width < 54:
        hint = "p s j/k g/G h q"
    bottom = "└ " + _fit(hint, max(0, panel_width - 4)) + " ┘"
    lines.append(_paint(_fit(bottom, panel_width), "structure", color=color, theme=theme))
    return _viewport(lines, height, scroll_offset)


def _fitting_toggles(
    sessions: Sequence[SupervisedSession],
    config: Config,
    width: int,
    *,
    auto_yes: bool,
    paused: bool,
    input_control: bool,
) -> str:
    """The most explicit switch line that keeps the waiting count on screen."""
    compact = compact_toggles(config, auto_yes=auto_yes, paused=paused, input_control=input_control)
    for explain in (True, False):
        line = toggles_line(sessions, config, auto_yes=auto_yes, paused=paused, explain=explain)
        if _cell_width(line) <= width:
            return line
    return f"{compact}   {_waiting_count(sessions)}"


def _waiting_count(sessions: Sequence[SupervisedSession]) -> str:
    waiting = sum(1 for session in sessions if session.state is SessionState.APPROVAL_PENDING)
    return f"waiting for approval: {waiting}"


def toggles_line(
    sessions: Sequence[SupervisedSession],
    config: Config,
    *,
    auto_yes: bool,
    paused: bool = False,
    explain: bool = True,
) -> str:
    """Both automation switches with their hotkeys, and who waits for approval."""
    if config.mode is Mode.OBSERVE:
        limit = "OFF"
    elif config.mode is Mode.ASK:
        limit = "ASK each"
    elif config.policy.allow_codex_auto_resume:
        limit = "ON (Claude + Codex)"
    else:
        limit = "ON (Claude)"
    if not auto_yes:
        yes, reason = "OFF", ""
    elif config.mode is Mode.ASK:
        yes, reason = "ON, inert", ": ask mode confirms each action"
    elif config.mode is Mode.OBSERVE:
        yes, reason = "ON, inert", ": observe mode sends nothing"
    elif paused:
        yes, reason = "ON, inert", ": paused"
    else:
        yes, reason = "ON", " - approves all but dangerous"
    return (
        f"[A] auto-resume on limit: {limit}   "
        f"[y] auto-yes on permission prompts: {yes}{reason if explain else ''}   "
        f"{_waiting_count(sessions)}"
    )


def compact_toggles(
    config: Config, *, auto_yes: bool, paused: bool = False, input_control: bool = True
) -> str:
    resume = "OFF" if config.mode is Mode.OBSERVE else "ASK" if config.mode is Mode.ASK else "ON"
    yes = "OFF" if not auto_yes else "ON" if config.mode is Mode.AUTO and not paused else "ON/inert"
    capacity = capacity_retry_state(config, paused=paused, input_control=input_control)
    return f"[A]{resume} [y]{yes} cap:{capacity}"


def capacity_retry_state(
    config: Config, *, paused: bool = False, input_control: bool = True
) -> str:
    """Describe the configured capacity gate, not an authorization decision."""
    if not config.policy.allow_codex_capacity_retry:
        return "OFF"
    return "ON" if config.mode is Mode.AUTO and not paused and input_control else "ON/inert"


def render_line(session: SupervisedSession, now: datetime) -> str:
    """One-line observe-mode output, in the shape the vision sketches."""
    stamp = now.astimezone().strftime("%H:%M:%S")
    suffix = ""
    if session.state in {SessionState.LIMIT_BLOCKED, SessionState.WAITING_FOR_RESET}:
        suffix = f" until {format_reset(session.reset_at, now)}"
    return (
        f"[{stamp}] {session.provider_name} {session.identity.tty}: {session.state.value}{suffix}"
        f" quota={quota_state(session.quota, now)}"
        f" quota_reset={format_reset(session.quota.next_reset, now)}"
    )
