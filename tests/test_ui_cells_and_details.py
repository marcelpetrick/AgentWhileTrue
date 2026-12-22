# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Pins dashboard cell text: fitting, wrapping, resets, meters, accounts, details and toggles."""

import time
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from agent_while_true import ui
from agent_while_true.config import Config, Mode, Policy
from agent_while_true.quota import Availability, QuotaSnapshot, QuotaWindow
from agent_while_true.service_health import HealthState, ProviderHealth
from agent_while_true.states import SessionState
from tests.test_ui_rendered_dashboard import _claude, _codex

NOW = datetime(2026, 9, 5, 20, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _utc_and_fixed_version(monkeypatch):
    monkeypatch.setenv("TZ", "UTC")
    time.tzset()
    monkeypatch.setattr(ui, "__version__", "9.9.9")
    yield
    monkeypatch.undo()
    time.tzset()


# -- text cells -----------------------------------------------------------------


def test_safe_text_strips_escapes_and_control_characters() -> None:
    assert ui._safe_text("a\x1b]0;title\x07b\x1b]2;x\x1b\\c\x1b[1;31md") == "abcd"
    assert ui._safe_text("t\tab\x00\x1f\x7f\x80\x9f!") == "tab!"
    assert ui._safe_text("\xa0ok") == "\xa0ok"
    assert ui._safe_text(42) == "42"


def test_cell_width_counts_wide_and_combining_characters() -> None:
    assert ui._cell_width("abc") == 3
    assert ui._cell_width("界a") == 3
    assert ui._cell_width("Ａ") == 2  # noqa: RUF001 - a full-width letter is the point
    assert ui._cell_width("éx") == 2
    assert ui._cell_width("ä") == 1


def test_fit_pads_and_truncates_by_cell_width() -> None:
    assert ui._fit("abc", 0) == ""
    assert ui._fit("abc", -1) == ""
    assert ui._fit("abc", 2) == "ab"
    assert ui._fit("abc", 5) == "abc  "
    assert ui._fit("界界", 3) == "界 "
    assert ui._fit("界界", 4) == "界界"
    assert ui._fit("ä界", 2) == "ä "
    assert ui._fit("é", 2) == "é "
    assert ui._fit("\x1b[31mred", 4) == "red "


def test_wrap_splits_by_cell_width() -> None:
    assert ui._wrap("abc", 0) == [""]
    assert ui._wrap("", 4) == [""]
    assert ui._wrap("abcdefg", 3) == ["abc", "def", "g"]
    assert ui._wrap("abcdef", 3) == ["abc", "def"]
    assert ui._wrap("界界界", 4) == ["界界", "界"]
    assert ui._wrap("a界b", 2) == ["a", "界", "b"]
    assert ui._wrap("界ä", 1) == ["?", "ä"]
    assert ui._wrap("äé", 2) == ["äé"]
    assert ui._wrap("\x1b[1mab\x00c", 2) == ["ab", "c"]


# -- resets and meters ---------------------------------------------------------------


def test_reset_clock_boundaries() -> None:
    assert ui.format_reset(NOW, NOW) == "20:00"
    assert ui.format_reset(NOW - timedelta(microseconds=1), NOW) == "due"
    assert ui.format_reset(NOW + timedelta(hours=24) - timedelta(seconds=1), NOW) == "19:59"
    assert ui.format_reset(NOW + timedelta(hours=24), NOW) == "+24h"
    assert ui.format_reset(NOW + timedelta(hours=24, seconds=1), NOW) == "+25h"
    assert ui.format_reset(NOW + timedelta(hours=48) - timedelta(seconds=1), NOW) == "+48h"
    assert ui.format_reset(NOW + timedelta(hours=48), NOW) == "+2d"
    assert ui.format_reset(NOW + timedelta(hours=48, seconds=1), NOW) == "+3d"
    assert ui.format_reset(None, NOW) == "-"


def test_reset_countdown_boundaries() -> None:
    assert ui.format_reset_in(None, NOW) == "-"
    assert ui.format_reset_in(NOW, NOW) == "due"
    assert ui.format_reset_in(NOW + timedelta(seconds=1), NOW) == "1h"
    assert ui.format_reset_in(NOW + timedelta(hours=1), NOW) == "1h"
    assert ui.format_reset_in(NOW + timedelta(hours=1, seconds=1), NOW) == "2h"
    assert ui.format_reset_in(NOW + timedelta(hours=48) - timedelta(seconds=1), NOW) == "48h"
    assert ui.format_reset_in(NOW + timedelta(hours=48), NOW) == "2d"
    assert ui.format_reset_in(NOW + timedelta(hours=72, seconds=1), NOW) == "4d"


def _snapshot(*windows: QuotaWindow, **fields) -> QuotaSnapshot:
    return QuotaSnapshot(
        fields.pop("provider", "codex"),
        fields.pop("availability", Availability.AVAILABLE),
        fields.pop("source", "test"),
        fields.pop("observed_at", NOW),
        windows,
        **fields,
    )


@pytest.mark.parametrize(
    ("used", "meter"),
    [
        (-5.0, "[░░░░░]   0%"),
        (0.0, "[░░░░░]   0%"),
        (10.0, "[░░░░░]  10%"),
        (10.5, "[░░░░░]  10%"),  # round() halves to even: 10, then 0.5 -> 0
        (30.0, "[██░░░]  30%"),
        (50.0, "[██░░░]  50%"),
        (70.0, "[████░]  70%"),
        (89.0, "[████░]  89%"),
        (90.0, "[████░]  90%"),
        (91.0, "[█████]  91%"),
        (99.6, "[█████] 100%"),
        (250.0, "[█████] 100%"),
    ],
)
def test_quota_meter(used: float, meter: str) -> None:
    snapshot = _snapshot(QuotaWindow("weekly", used, None))
    assert ui.quota_meter(snapshot, "weekly") == meter
    assert ui.quota_meter(snapshot, "session") == "-"


def test_quota_meter_with_reset_uses_its_own_window() -> None:
    snapshot = _snapshot(
        QuotaWindow("session", 40.0, NOW + timedelta(hours=2)),
        QuotaWindow("weekly", 100.0, None),
    )
    assert ui.quota_meter_with_reset(snapshot, "session", NOW) == "[██░░░]  40% 2h"
    assert ui.quota_meter_with_reset(snapshot, "weekly", NOW) == "[█████] 100% -"
    assert ui.quota_meter_with_reset(snapshot, "other", NOW) == "-"


def test_quota_state_marks_old_known_samples_stale() -> None:
    assert ui.quota_state(_snapshot(), NOW) == "AVAILABLE"
    assert ui.quota_state(_snapshot(observed_at=None), NOW) == "STALE"
    unknown = _snapshot(availability=Availability.UNKNOWN, observed_at=None)
    assert ui.quota_state(unknown, NOW) == "UNKNOWN"
    exhausted = _snapshot(availability=Availability.EXHAUSTED, observed_at=NOW)
    assert ui.quota_state(exhausted, NOW) == "EXHAUSTED"


def test_render_quota_lines() -> None:
    snapshot = _snapshot(
        QuotaWindow("session", 100.0, NOW + timedelta(hours=2)),
        QuotaWindow("weekly", 7.25, None),
        provider="claude",
        availability=Availability.EXHAUSTED,
        source="statusline",
        note="bridge sample",
    )
    assert ui.render_quota(snapshot, now=NOW, identity="claude · pid 7") == "\n".join(
        [
            "Claude claude · pid 7",
            "  availability: EXHAUSTED",
            "  source:       statusline",
            "  detail:       bridge sample",
            "  session       100.0%  reset 22:00 (2h)",
            "  weekly          7.2%  reset - (-)",
        ]
    )
    assert ui.render_quota(_snapshot(), now=NOW) == "\n".join(
        [
            "Codex",
            "  availability: AVAILABLE",
            "  source:       test",
            "  windows:      no usable data",
        ]
    )


# -- service health -------------------------------------------------------------------


def test_health_text() -> None:
    never = ProviderHealth("openai", HealthState.UNKNOWN, "not-checked")
    assert ui._health_text(never, NOW, 10.0) == "UNKNOWN (never; not-checked)"
    online = ProviderHealth("openai", HealthState.ONLINE, "fine", NOW - timedelta(seconds=10))
    assert ui._health_text(online, NOW, 10.0) == "ONLINE (10s ago)"
    assert ui._health_text(online, NOW, 9.9) == "UNKNOWN (10s ago; stale-status)"
    outage = ProviderHealth("openai", HealthState.OUTAGE, "", NOW + timedelta(seconds=3))
    assert ui._health_text(outage, NOW, 10.0) == "OUTAGE (0s ago)"
    degraded = replace(outage, state=HealthState.DEGRADED, detail="api", checked_at=NOW)
    assert ui._health_text(degraded, NOW, 10.0) == "DEGRADED (0s ago; api)"
    rounding = replace(online, checked_at=NOW - timedelta(seconds=2.6))
    assert ui._health_text(rounding, NOW, 10.0) == "ONLINE (3s ago)"


def _services_line(config: Config, age: float) -> str:
    health = {
        "openai": ProviderHealth("openai", HealthState.ONLINE, "", NOW - timedelta(seconds=age))
    }
    text = ui.render_status([], now=NOW, config=config, service_health=health, width=120)
    return text.split("\n")[6]


def test_service_health_goes_stale_after_twice_the_poll_interval_but_not_below_ten_seconds() -> (
    None
):
    fast = Config(service_status_interval=1.0)
    assert "OpenAI: ONLINE (10s ago)" in _services_line(fast, 10)
    assert "OpenAI: UNKNOWN (11s ago; stale-status)" in _services_line(fast, 11)
    slow = Config(service_status_interval=30.0)
    assert "OpenAI: ONLINE (60s ago)" in _services_line(slow, 60)
    assert "OpenAI: UNKNOWN (61s ago; stale-status)" in _services_line(slow, 61)
    assert "Anthropic: UNKNOWN (never)" in _services_line(slow, 0)


# -- accounts ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("label", "redacted"),
    [
        ("claude-work · dev@example.test", "claude-work · d…@e….test"),
        ("dev@example.test", "d…@e….test"),
        ("dev@localhost", "d…@l…"),
        ("a · b · dev@mail.example.test", "a · b · d…@m….test"),
        ("claude-work", "claude-work"),
        ("unavailable", "unavailable"),
        ("codex · not-an-email", "codex · not-an-email"),
    ],
)
def test_redact_account_label(label: str, redacted: str) -> None:
    assert ui.redact_account_label(label) == redacted


@pytest.mark.parametrize(
    ("profile", "redacted"),
    [
        ("claude-dmo", "claude"),
        ("codex-team-a", "codex"),
        ("claude", "claude"),
        ("gemini-dmo", "gemini-dmo"),
        ("-", "-"),
    ],
)
def test_redact_profile(profile: str, redacted: str) -> None:
    assert ui.redact_profile(profile) == redacted


def test_account_columns() -> None:
    assert ui.account_columns("claude-dmo · dev@example.test") == (
        "claude-dmo",
        "dev@example.test",
    )
    assert ui.account_columns("claude-dmo · dev@example.test", redact=True) == (
        "claude",
        "d…@e….test",
    )
    assert ui.account_columns("claude-dmo") == ("claude-dmo", "-")
    assert ui.account_columns("claude-dmo", redact=True) == ("claude", "-")
    assert ui.account_columns("unavailable") == ("-", "unavailable")


# -- toggles ---------------------------------------------------------------------------


def _config(mode: Mode, **policy) -> Config:
    return Config(mode=mode, policy=Policy(**policy))


@pytest.mark.parametrize(
    ("config", "auto_yes", "text"),
    [
        (
            _config(Mode.OBSERVE),
            False,
            "[A] auto-resume on limit: OFF   [y] auto-yes on permission prompts: OFF",
        ),
        (
            _config(Mode.OBSERVE),
            True,
            "[A] auto-resume on limit: OFF   "
            "[y] auto-yes on permission prompts: ON, inert: observe mode sends nothing",
        ),
        (
            _config(Mode.ASK, allow_codex_auto_resume=True),
            True,
            "[A] auto-resume on limit: ASK each   "
            "[y] auto-yes on permission prompts: ON, inert: ask mode confirms each action",
        ),
        (
            _config(Mode.AUTO),
            True,
            "[A] auto-resume on limit: ON (Claude)   "
            "[y] auto-yes on permission prompts: ON - approves all but dangerous",
        ),
        (
            _config(Mode.AUTO, allow_codex_auto_resume=True),
            False,
            "[A] auto-resume on limit: ON (Claude + Codex)   "
            "[y] auto-yes on permission prompts: OFF",
        ),
    ],
)
def test_toggles_line(config: Config, auto_yes: bool, text: str) -> None:
    waiting = replace(_codex(), state=SessionState.APPROVAL_PENDING)
    sessions = [waiting, _claude(), waiting]
    assert ui.toggles_line(sessions, config, auto_yes=auto_yes) == (
        f"{text}   waiting for approval: 2"
    )


@pytest.mark.parametrize(
    ("mode", "auto_yes", "paused", "control", "text"),
    [
        (Mode.OBSERVE, False, False, True, "[A]OFF [y]OFF cap:ON/inert"),
        (Mode.OBSERVE, True, False, True, "[A]OFF [y]ON/inert cap:ON/inert"),
        (Mode.ASK, True, False, True, "[A]ASK [y]ON/inert cap:ON/inert"),
        (Mode.AUTO, True, False, True, "[A]ON [y]ON cap:ON"),
        (Mode.AUTO, False, True, True, "[A]ON [y]OFF cap:ON/inert"),
        (Mode.AUTO, True, True, True, "[A]ON [y]ON/inert cap:ON/inert"),
        (Mode.AUTO, False, False, False, "[A]ON [y]OFF cap:ON/inert"),
    ],
)
def test_compact_toggles(mode, auto_yes, paused, control, text) -> None:
    config = Config(mode=mode)
    assert (
        ui.compact_toggles(config, auto_yes=auto_yes, paused=paused, input_control=control) == text
    )


def test_compact_toggles_default_to_running_with_control() -> None:
    assert ui.compact_toggles(Config(mode=Mode.AUTO), auto_yes=False) == "[A]ON [y]OFF cap:ON"


def test_capacity_retry_state() -> None:
    assert ui.capacity_retry_state(Config(mode=Mode.AUTO)) == "ON"
    assert ui.capacity_retry_state(Config(mode=Mode.AUTO), paused=True) == "ON/inert"
    assert ui.capacity_retry_state(Config(mode=Mode.AUTO), input_control=False) == "ON/inert"
    assert ui.capacity_retry_state(Config(mode=Mode.ASK)) == "ON/inert"
    off = _config(Mode.AUTO, allow_codex_capacity_retry=False)
    assert ui.capacity_retry_state(off) == "OFF"


# -- one-line observe output --------------------------------------------------------------


@pytest.mark.parametrize(
    ("state", "suffix"),
    [
        (SessionState.LIMIT_BLOCKED, " until 21:00"),
        (SessionState.WAITING_FOR_RESET, " until 21:00"),
        (SessionState.RESET_GRACE_PERIOD, ""),
        (SessionState.ACTIVE, ""),
    ],
)
def test_render_line(state: SessionState, suffix: str) -> None:
    session = replace(_claude(), state=state)
    assert ui.render_line(session, NOW) == (
        f"[20:00:00] claude pts/3: {state.value}{suffix} quota=EXHAUSTED quota_reset=23:00"
    )


# -- detail panel --------------------------------------------------------------------------


def test_details_for_an_unobserved_session() -> None:
    details = ui.session_details(_claude(), NOW, 2.0, paused=True, capacity_retry_status="OFF")
    assert details == [
        "Session: claude pts/3 PID 15102",
        "Title: beta : Claude",
        "Profile: claude-work",
        "Account: dev@example.test",
        "Last decision: not evaluated (not observed)",
        "Observation: not observed; STALE",
        "Recognized state: not observed",
        "Patterns: none",
        "Model policy: stay with same model; model dialogs stay manual unless an exact stay "
        "choice is tested.",
        "Paid choices: human only; never selected by automation.",
        "Capacity retry: OFF; exact Codex capacity error only, fresh available quota, same "
        "model and bounded attempts required.",
        "Quota: EXHAUSTED; source=statusline; age=30s ago",
        "Quota detail: from bridge",
        "Exhausted windows (last sample): session",
        "Next check: paused; continuation is not guaranteed",
        "Cached evidence only; every action requires fresh policy and identity checks.",
    ]


def test_details_redact_and_report_staleness_by_interval() -> None:
    session = replace(
        _claude(),
        observed_at=NOW - timedelta(seconds=4),
        decision_at=NOW + timedelta(seconds=1),
        matched_ids=("a", "b"),
        quota=_snapshot(
            QuotaWindow("weekly", 100.0, None),
            QuotaWindow("session", 100.0, None),
            observed_at=None,
        ),
    )
    details = ui.session_details(session, NOW, 2.0, redact_accounts=True)
    assert details[2:8] == [
        "Profile: claude",
        "Account: d…@e….test",
        "Last decision: not evaluated (clock changed; recheck required)",
        "Observation: 4s ago",
        "Recognized state: not observed",
        "Patterns: a, b",
    ]
    assert details[11:14] == [
        "Quota: STALE; source=test; age=not observed",
        "Quota detail: none",
        "Exhausted windows (last sample): session, weekly",
    ]
    assert (
        ui.session_details(replace(session, observed_at=NOW - timedelta(seconds=4.1)), NOW, 2.0)[5]
        == "Observation: 4s ago; STALE"
    )
    future = replace(session, observed_at=NOW + timedelta(seconds=1))
    assert ui.session_details(future, NOW, 2.0)[5] == (
        "Observation: clock changed; recheck required; STALE"
    )


def test_details_name_the_scheduled_check(monkeypatch) -> None:
    session = replace(_claude(), next_check_at=NOW + timedelta(minutes=5))
    assert ui.session_details(session, NOW, 1.5)[-2] == (
        "Next check: 2026-09-05T20:05:00+00:00; continuation is not guaranteed"
    )
    verifying = replace(session, verify_after=NOW + timedelta(seconds=7))
    assert ui.session_details(verifying, NOW, 1.5)[-2] == (
        "Next check: 2026-09-05T20:00:07+00:00; continuation is not guaranteed"
    )
    assert ui.session_details(_claude(), NOW, 1.5)[-2] == (
        "Next check: next scan (every 1.5s); continuation is not guaranteed"
    )


@pytest.mark.parametrize(
    ("provider", "fields", "approval"),
    [
        (
            "claude",
            {"approval_exact": True, "approval_stuck": True, "approval_resent": True},
            "exact permission menu; auto-yes pressed Enter twice and it stayed - answer it in "
            "its tab",
        ),
        (
            "codex",
            {"approval_exact": True, "approval_stuck": True},
            "exact permission menu; auto-yes pressed Enter once and it stayed - answer it in "
            "its tab",
        ),
        ("claude", {"approval_exact": True}, "exact permission menu; auto-yes may answer it"),
        (
            "claude",
            {"approval_exact": True, "approval_danger": "force-push"},
            "exact permission menu; auto-yes may answer it",
        ),
        (
            "claude",
            {"approval_danger": "force-push"},
            "danger rule force-push; answer it in its tab",
        ),
        (
            "claude",
            {"approval_stuck": True},
            "permission prompt of an untested shape; answer it in its tab",
        ),
    ],
)
def test_details_explain_a_pending_permission(provider, fields, approval) -> None:
    session = replace(
        _claude(),
        provider_name=provider,
        observed_state="APPROVAL_PENDING",
        approval_status="auto-yes-off",
        **fields,
    )
    details = ui.session_details(session, NOW, 1.0)
    assert details[6:10] == [
        "Recognized state: APPROVAL_PENDING",
        "Patterns: none",
        f"Approval: {approval}",
        "Approval automation: auto-yes-off",
    ]
    assert len(details) == 18


# -- viewport ------------------------------------------------------------------------------


@pytest.mark.parametrize(("height", "rows"), [(1, 1), (3, 1), (4, 2), (5, 3), (6, 4), (40, 4)])
def test_viewport_header_rows(height: int, rows: int) -> None:
    assert ui.viewport_header_rows(height) == rows


@pytest.mark.parametrize(
    ("count", "height", "offset", "clamped"),
    [
        (10, None, 5, 0),
        (10, 10, 5, 0),
        (10, 9, 5, 1),
        (10, 9, -3, 0),
        (20, 8, 100, 12),
        (20, 2, 100, 17),
        (20, 3, 100, 17),
        (20, 4, 100, 16),
        (20, 8, 4, 4),
    ],
)
def test_clamp_scroll_offset(count, height, offset, clamped) -> None:
    assert ui.clamp_scroll_offset(count, height, offset) == clamped


def test_viewport_keeps_header_and_footer() -> None:
    text = "\n".join(f"L{index}" for index in range(10))
    assert ui.render_viewport(text, None, 3) == text
    assert ui.render_viewport(text, 0, 0) == ""
    assert ui.render_viewport("", 5, 0) == ""
    assert ui.render_viewport(text, 1, 0) == "L9"
    assert ui.render_viewport(text, 2, 4) == "L0\nL9"
    assert ui.render_viewport(text, 3, 0) == "L0\nL1\nL9"
    assert ui.render_viewport(text, 3, 2) == "L0\nL3\nL9"
    assert ui.render_viewport(text, 5, 1) == "L0\nL1\nL2\nL4\nL9"
    assert ui.render_viewport(text, 7, 0) == "L0\nL1\nL2\nL3\nL4\nL5\nL9"
    assert ui.render_viewport(text, 7, 99) == "L0\nL1\nL2\nL3\nL7\nL8\nL9"


# -- whip colours ---------------------------------------------------------------------------


def test_whip_roles() -> None:
    assert [ui.whip_role("dark", part) for part in ("blank", "handle", "lash", "burst", "art")] == [
        "surface",
        "warning",
        "text",
        "danger",
        "accent",
    ]
    assert ui.whip_role("cga", "handle") == "structure"
    assert ui.whip_role("cga", "burst") == "healthy"
    assert ui.whip_role("cga", "lash") == "text"
    assert ui.whip_role("dark", "unknown") == "text"


def test_whip_frames() -> None:
    rows = [[("=", "handle"), ("~ ", "lash")], [("  ", "blank"), ("*", "burst")]]
    assert ui.paint_whip_frame(rows, color=False, theme="dark") == "=~\n  *"
    assert ui.paint_whip_frame(rows, color=True, theme="plain") == "=~\n  *"
    assert ui.paint_whip_frame(rows, color=True, theme="cga") == (
        "\x1b[1;96;40m=\x1b[0m\x1b[97;40m~ \x1b[0m\n\x1b[37;40m  \x1b[0m\x1b[1;96;40m*\x1b[0m"
    )
