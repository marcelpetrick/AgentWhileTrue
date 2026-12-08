# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests for status rendering."""

import re
import unicodedata
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from agent_while_true.config import Config, Mode
from agent_while_true.fsm import SupervisedSession
from agent_while_true.proc import ProcessIdentity
from agent_while_true.quota import Availability, QuotaSnapshot, QuotaWindow
from agent_while_true.service_health import HealthState, ProviderHealth
from agent_while_true.states import SessionState
from agent_while_true.terminal.base import SessionRef
from agent_while_true.ui import (
    format_reset,
    format_reset_in,
    render_line,
    render_quota,
    render_status,
)

NOW = datetime(2026, 9, 5, 20, 0, tzinfo=UTC)
REF = SessionRef("konsole", "org.kde.konsole-1", "/Sessions/2")
IDENTITY = ProcessIdentity(pid=15102, start_time=1, tty="pts/3", exe="/opt/claude")


def _session(**overrides) -> SupervisedSession:
    base = {
        "ref": REF,
        "identity": IDENTITY,
        "provider_name": "claude",
        "title": "beta : claude",
        "state": SessionState.WAITING_FOR_RESET,
        "reset_at": NOW + timedelta(hours=1),
    }
    return SupervisedSession(**{**base, **overrides})


def test_status_lists_each_session() -> None:
    text = render_status(
        [_session()],
        now=NOW,
        config=Config(mode=Mode.AUTO),
    )
    assert "WAITING_FOR_RESET" in text
    assert "15102" in text
    assert "mode=auto" in text
    assert "watching 1 session" in text
    assert "QUOTA" in text
    assert "Agent While True" in text
    assert "h help" in text
    assert "ACCOUNT" in text


def test_full_auto_mode_and_toggle_are_explicit_in_dashboard() -> None:
    config = Config(
        mode=Mode.AUTO,
        policy=replace(Config().policy, allow_codex_auto_resume=True),
    )
    text = render_status([_session()], now=NOW, config=config, show_help=True)
    assert "mode=full-auto" in text
    assert "A auto-resume" in text
    assert "toggle auto-resume on limit: observe <-> full-auto" in text
    assert "[A] auto-resume on limit: ON (Claude + Codex)" in text


def test_status_handles_nothing_selected() -> None:
    text = render_status([], now=NOW, config=Config())
    assert "(nothing selected)" in text


def test_reset_beyond_a_day_is_not_shown_as_a_clock_time() -> None:
    # "12:00" for something three days out would be actively misleading.
    assert format_reset(NOW + timedelta(days=3), NOW) == "+3d"
    assert format_reset(NOW + timedelta(days=3, hours=1), NOW) == "+4d"


def test_the_reset_column_switches_to_days_where_the_countdown_does() -> None:
    # Below two days the clock column counts hours, like the countdown; a bare
    # "HH:MM" is only shown within the next 24 hours, where it is unambiguous.
    assert format_reset(NOW + timedelta(hours=30), NOW) == "+30h"
    assert format_reset(NOW + timedelta(hours=47, minutes=1), NOW) == "+48h"
    assert format_reset(NOW + timedelta(hours=48), NOW) == "+2d"
    assert format_reset(NOW + timedelta(hours=2), NOW) == (
        (NOW + timedelta(hours=2)).astimezone().strftime("%H:%M")
    )


def test_a_passed_reset_reads_as_due() -> None:
    assert format_reset(NOW - timedelta(minutes=1), NOW) == "due"


def test_no_reset_renders_as_a_dash() -> None:
    assert format_reset(None, NOW) == "-"


@pytest.mark.parametrize(
    ("delta", "expected"),
    [
        (timedelta(minutes=1), "1h"),
        (timedelta(hours=35), "35h"),
        # F4, screenshot 2026-09-18 14:37: 37-47 h read "2d" beside a "34h".
        (timedelta(hours=36), "36h"),
        (timedelta(hours=47, minutes=30), "48h"),
        (timedelta(hours=48), "2d"),
        (timedelta(hours=49), "3d"),
        (timedelta(days=3), "3d"),
        (timedelta(seconds=-1), "due"),
    ],
)
def test_compact_reset_countdown(delta: timedelta, expected: str) -> None:
    assert format_reset_in(NOW + delta, NOW) == expected


def test_observe_line_shape() -> None:
    line = render_line(_session(state=SessionState.LIMIT_BLOCKED), NOW)
    assert "claude pts/3: LIMIT_BLOCKED" in line
    assert "until" in line
    assert "quota=UNKNOWN" in line


def test_observe_line_for_an_active_session_has_no_until() -> None:
    line = render_line(_session(state=SessionState.ACTIVE, reset_at=None), NOW)
    assert "ACTIVE" in line
    assert "until" not in line


def test_quota_view_shows_usage_reset_and_errors() -> None:
    snapshot = QuotaSnapshot(
        provider="claude",
        availability=Availability.EXHAUSTED,
        source="statusline",
        observed_at=NOW,
        windows=(QuotaWindow("session", 100.0, NOW + timedelta(hours=1)),),
        note="limit-reached",
    )
    text = render_quota(snapshot, now=NOW, identity="pts/3 PID 12")
    assert "EXHAUSTED" in text
    assert "100.0%" in text
    assert (NOW + timedelta(hours=1)).astimezone().strftime("%H:%M") in text
    assert "(1h)" in text
    assert "limit-reached" in text


def test_dashboard_shows_per_session_account_and_usage_meters() -> None:
    quota = QuotaSnapshot(
        provider="codex",
        availability=Availability.AVAILABLE,
        source="rollout",
        observed_at=NOW,
        windows=(
            QuotaWindow("session", 84.0, NOW + timedelta(hours=1)),
            QuotaWindow("weekly", 77.0, NOW + timedelta(days=3)),
        ),
    )
    session = _session(
        provider_name="codex",
        account_label="codex-dmo · work@example.com",
        quota=quota,
    )

    text = render_status([session], now=NOW, config=Config())

    assert "PROFILE" in text
    row = next(line for line in text.splitlines() if "work@example.com" in line)
    assert row.index("codex-dmo") < row.index("work@example.com")
    assert "84%" in text
    assert "77%" in text
    assert "/16" not in text
    assert "/23" not in text
    assert "[████░]" in text
    assert "84% 1h" in text
    assert "77% 3d" in text


@pytest.mark.parametrize("width", [80, 168])
def test_dashboard_redacts_account_email_everywhere(width: int) -> None:
    session = _session(account_label="codex-dmo · work@example.com")

    text = render_status(
        [session],
        now=NOW,
        config=Config(),
        width=width,
        show_details=True,
        redact_accounts=True,
    )

    assert "work@example.com" not in text
    assert "codex-dmo" not in text
    assert "Profile: codex" in text
    assert "Account: w…@e….com" in text
    assert "accounts=redacted" in text


@pytest.mark.parametrize(
    ("label", "profile", "account"),
    [
        ("claude-dmo · me@work.example.com", "claude-dmo", "me@work.example.com"),
        ("claude-dmo", "claude-dmo", "-"),
        ("unavailable", "-", "unavailable"),
    ],
    ids=["resolved", "profile-only", "unknown"],
)
def test_account_labels_split_into_profile_and_account_cells(
    label: str, profile: str, account: str
) -> None:
    from agent_while_true.ui import account_columns

    assert account_columns(label) == (profile, account)


@pytest.mark.parametrize(
    ("label", "profile", "account"),
    [
        ("claude-dmo · me@work.example.com", "claude", "m…@w….com"),
        ("codex-dmo · me@work.example.com", "codex", "m…@w….com"),
        ("claude-dmo", "claude", "-"),
        ("codex-profile", "codex", "-"),
        ("claude · me@example.com", "claude", "m…@e….com"),
        ("unavailable", "-", "unavailable"),
        ("shell-dmo", "shell-dmo", "-"),
    ],
    ids=["claude-dmo", "codex-dmo", "profile-only", "custom-home", "default", "unknown", "other"],
)
def test_redaction_drops_the_profile_suffix_and_masks_the_email(
    label: str, profile: str, account: str
) -> None:
    from agent_while_true.ui import account_columns

    assert account_columns(label, redact=True) == (profile, account)


@pytest.mark.parametrize("width", [80, 168])
def test_a_redacted_dashboard_names_no_profile_suffix(width: int) -> None:
    sessions = [
        _session(account_label="claude-dmo · work@example.com"),
        _session(account_label="codex-dmo"),
    ]
    text = render_status(
        sessions, now=NOW, config=Config(), width=width, show_details=True, redact_accounts=True
    )
    assert "-dmo" not in text
    plain = render_status(sessions, now=NOW, config=Config(), width=width, show_details=True)
    assert "claude-dmo" in plain


def test_the_profile_is_shown_before_any_account_lookup() -> None:
    """The headless service knows the profile from /proc before anyone attaches."""
    text = render_status([_session(account_label="claude-dmo")], now=NOW, config=Config())

    row = next(line for line in text.splitlines() if "claude-dmo" in line)
    assert "unavailable" not in row


def test_account_redaction_leaves_non_email_labels_unchanged() -> None:
    text = render_status(
        [_session(account_label="unavailable")],
        now=NOW,
        config=Config(),
        redact_accounts=True,
    )
    assert "unavailable" in text


def test_dashboard_shows_cached_service_health() -> None:
    health = {
        "openai": ProviderHealth("openai", HealthState.ONLINE, "ok", NOW),
        "anthropic": ProviderHealth("anthropic", HealthState.DEGRADED, "incident", NOW),
    }
    text = render_status(
        [_session()],
        now=NOW + timedelta(seconds=1),
        config=Config(),
        service_health=health,
    )
    assert "OpenAI: ONLINE (1s ago)" in text
    assert "Anthropic: DEGRADED" in text
    assert "incident" in text


def test_dashboard_explains_service_errors_and_refuses_stale_online_state() -> None:
    health = {
        "openai": ProviderHealth("openai", HealthState.ONLINE, "ok", NOW),
        "anthropic": ProviderHealth(
            "anthropic", HealthState.DEGRADED, "Claude Code=degraded_performance", NOW
        ),
    }
    text = render_status(
        [],
        now=NOW + timedelta(minutes=3),
        config=Config(service_status_interval=60),
        service_health=health,
    )
    assert "OpenAI: UNKNOWN (180s ago; stale-status)" in text
    assert "Anthropic: UNKNOWN (180s ago; stale-status)" in text


def test_colored_dashboard_and_help_are_optional() -> None:
    plain = render_status([_session()], now=NOW, config=Config(), show_help=True)
    colored = render_status(
        [_session()], now=NOW, config=Config(), show_help=True, color=True, theme="vivid"
    )
    assert "\x1b[" not in plain
    assert "refresh faster / slower" in plain
    assert "\x1b[" in colored
    assert "\x1b[38;5;231;48;5;17m" in colored
    assert "│" in colored
    assert "└" in colored


def test_cga_and_amber_themes_use_distinct_palettes() -> None:
    cga = render_status([_session()], now=NOW, config=Config(), color=True, theme="cga")
    amber = render_status([_session()], now=NOW, config=Config(), color=True, theme="amber")
    assert "\x1b[1;96;40m" in cga
    assert "\x1b[1;38;5;214;48;5;52m" in amber
    assert cga != amber


def test_every_theme_renders_a_complete_fixed_width_panel() -> None:
    ansi = re.compile(r"\x1b\[[0-9;]*m")
    for theme in ("dark", "vivid", "cga", "amber", "plain"):
        text = render_status(
            [_session()], now=NOW, config=Config(), color=theme != "plain", theme=theme
        )
        assert all(len(ansi.sub("", line)) == 168 for line in text.splitlines())


def test_reset_headings_explain_their_values() -> None:
    text = render_status([_session()], now=NOW, config=Config())
    assert "PROMPT RESET" in text
    assert "QUOTA RESET" in text


def test_codex_node_launcher_is_presented_as_codex() -> None:
    session = _session(provider_name="codex", title="AgentWhileTrue : node")
    text = render_status([session], now=NOW, config=Config())
    assert "AgentWhileTrue : Codex" in text
    assert "AgentWhileTrue : node" not in text


def test_dashboard_can_show_persisted_history() -> None:
    text = render_status(
        [_session()],
        now=NOW,
        config=Config(),
        events=["event=state_change session=/Sessions/2 state=LIMIT_BLOCKED"],
        history_length=10,
    )
    assert "HISTORY (last 10)" in text
    assert "event=state_change" in text


def test_dashboard_renders_only_selected_rows_from_retained_history() -> None:
    events = [f"event=resume_sent attempt={number}" for number in range(50)]
    text = render_status([_session()], now=NOW, config=Config(), events=events, history_length=5)
    assert "HISTORY (last 5)" in text
    assert "attempt=44" not in text
    assert "attempt=45" in text
    assert "attempt=49" in text


def test_details_show_missing_and_stale_evidence_without_permission() -> None:
    session = _session(last_reason="quota-stale", observed_at=NOW - timedelta(minutes=20))
    text = render_status([session], now=NOW, config=Config(), show_details=True, paused=True)
    assert "quota-stale" in text
    assert "STALE" in text
    assert "not observed" in text
    assert "Next check: paused" in text
    assert "continuation is not guaranteed" in text


def test_detail_selection_wraps_and_reports_exhausted_windows() -> None:
    quota = QuotaSnapshot(
        "claude",
        Availability.EXHAUSTED,
        "statusline",
        NOW,
        (QuotaWindow("weekly", 100, NOW + timedelta(days=1)),),
    )
    session = _session(quota=quota, last_reason="weekly-exhausted")
    text = render_status(
        [_session(), session], now=NOW, config=Config(), show_details=True, detail_index=-1
    )
    assert "DETAIL 2/2" in text
    assert "weekly-exhausted" in text
    assert "Exhausted windows (last sample): weekly" in text


@pytest.mark.parametrize("width", [80, 120, 168, 200])
def test_dashboard_respects_explicit_widths(width: int) -> None:
    text = render_status([_session()], now=NOW, config=Config(), width=width)
    assert all(len(line) == width for line in text.splitlines())
    if width < 168:
        assert "ACCOUNT:" in text
        assert "SESSION:" in text
        assert "TYPE:" in text
    else:
        assert "ACCOUNT" in text
        assert "PROMPT RESET" in text


@pytest.mark.parametrize("theme", ["dark", "vivid", "cga", "amber", "plain"])
def test_narrow_dashboard_supports_every_theme(theme: str) -> None:
    text = render_status(
        [_session()], now=NOW, config=Config(), width=80, color=theme != "plain", theme=theme
    )
    assert "SESSION 1/1" in text
    if theme != "plain":
        assert "\x1b[" in text


def test_narrow_dashboard_wraps_unicode_and_strips_terminal_controls() -> None:
    session = _session(title="very-long-日本語-\x1b[31m-title-" + "x" * 100)
    text = render_status([session], now=NOW, config=Config(), width=40)
    assert "\x1b[31m" not in text
    assert "日本語" in text
    assert all(_display_width(line) == 40 for line in text.splitlines())


def test_small_viewport_keeps_navigation_and_reaches_history_end() -> None:
    events = [f"event=resume_sent attempt={number}" for number in range(12)]
    text = render_status(
        [_session()],
        now=NOW,
        config=Config(),
        width=80,
        height=6,
        scroll_offset=10**9,
        events=events,
        history_length=10,
        show_help=False,
    )
    assert len(text.splitlines()) == 6
    assert "j/k scroll" in text
    assert "└" in text
    assert "attempt=11" in text


def _display_width(line: str) -> int:
    plain = re.sub(r"\x1b\[[0-9;]*m", "", line)
    return sum(
        0 if unicodedata.combining(char) else 2 if unicodedata.east_asian_width(char) in "WF" else 1
        for char in plain
    )


@pytest.mark.parametrize("width", [1, 2, 4, 5, 20, 40, 80, 120, 168, 200])
@pytest.mark.parametrize("height", [1, 2, 3, 4, 12])
def test_small_colored_viewports_never_overflow(width: int, height: int) -> None:
    text = render_status(
        [_session(title="日本語 é " * 20)],
        now=NOW,
        config=Config(),
        width=width,
        height=height,
        color=True,
        show_details=True,
        show_help=True,
    )
    assert len(text.splitlines()) <= height
    assert all(_display_width(line) == width for line in text.splitlines())


def test_scrolling_makes_every_body_line_accessible() -> None:
    from agent_while_true.ui import render_viewport

    frame = render_status(
        [_session()],
        now=NOW,
        config=Config(),
        width=40,
        show_details=True,
        show_help=True,
        events=["last history entry with a long payload " * 3],
    )
    seen = set()
    for offset in range(len(frame.splitlines())):
        page = render_viewport(frame, 6, offset)
        assert "j/k g/G h q" in page
        seen.update(page.splitlines())
    assert set(frame.splitlines()) <= seen


def test_end_jump_can_scroll_back_and_resize_clamps_offset() -> None:
    from agent_while_true.tui import DashboardState
    from agent_while_true.ui import clamp_scroll_offset

    state = DashboardState.from_interval(2)
    state.handle("G")
    state.scroll_offset = clamp_scroll_offset(100, 20, state.scroll_offset)
    assert state.scroll_offset == 80
    state.handle("k")
    assert state.scroll_offset == 79
    state.scroll_offset = clamp_scroll_offset(10, 20, state.scroll_offset)
    assert state.scroll_offset == 0


@pytest.mark.parametrize("theme", ["dark", "vivid", "cga", "amber"])
def test_the_whip_is_painted_in_every_coloured_theme(theme: str) -> None:
    from agent_while_true import whip
    from agent_while_true.ui import _PALETTES, paint_whip_frame, whip_role

    palette = _PALETTES[theme]
    last = whip.frame_segments(80, 24)[-1]
    painted = paint_whip_frame(last, color=True, theme=theme)

    assert palette[whip_role(theme, "handle")] + whip.HANDLE in painted
    assert palette[whip_role(theme, "art")] + "____" in painted
    spark = palette[whip_role(theme, "burst")]
    assert spark + "*" in painted or spark + "\\" in painted
    # Every row starts in the theme and fills the screen.
    rows = painted.split("\n")
    assert len(rows) == 24
    assert all(row.startswith("\x1b[") for row in rows)
    assert all(len(re.sub(r"\x1b\[[0-9;]*m", "", row)) == 80 for row in rows)


@pytest.mark.parametrize(("theme", "color"), [("plain", True), ("dark", False)])
def test_an_uncoloured_whip_is_the_bare_ascii(theme: str, color: bool) -> None:
    from agent_while_true import whip
    from agent_while_true.ui import paint_whip_frame

    for rows, plain in zip(whip.frame_segments(80, 24), whip.frames(80, 24), strict=True):
        assert paint_whip_frame(rows, color=color, theme=theme) == plain


def test_every_whip_part_keeps_its_theme_background() -> None:
    """No part paints a coloured block onto the whip's screen."""
    from agent_while_true import whip
    from agent_while_true.ui import _PALETTES, whip_role

    for theme, palette in _PALETTES.items():
        background = re.search(r"48;5;\d+|4\dm", palette["surface"]).group(0)
        for part in whip.PARTS:
            assert background in palette[whip_role(theme, part)], (theme, part)
