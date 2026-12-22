# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Pins the exact plain dashboard text: header, table, cards, details, help and footer."""

import time
from datetime import UTC, datetime, timedelta

import pytest

from agent_while_true import ui
from agent_while_true.activity import RunActivity
from agent_while_true.config import Config, Mode, Policy
from agent_while_true.fsm import SupervisedSession
from agent_while_true.proc import ProcessIdentity
from agent_while_true.quota import Availability, QuotaSnapshot, QuotaWindow
from agent_while_true.service_health import HealthState, ProviderHealth
from agent_while_true.states import SessionState
from agent_while_true.terminal.base import SessionRef

NOW = datetime(2026, 9, 5, 20, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _utc_and_fixed_version(monkeypatch):
    """Clock columns are local time; the title carries the release number."""
    monkeypatch.setenv("TZ", "UTC")
    time.tzset()
    monkeypatch.setattr(ui, "__version__", "9.9.9")
    yield
    monkeypatch.undo()
    time.tzset()


def _box(text: str, width: int) -> str:
    return f"│ {text:<{width - 4}} │"


def _top(title: str, width: int) -> str:
    return f"┌─ {title} ".ljust(width - 1, "─") + "┐"


def _bottom(hint: str, width: int) -> str:
    return f"└ {hint:<{width - 4}} ┘"


def _claude() -> SupervisedSession:
    return SupervisedSession(
        ref=SessionRef("konsole", "org.kde.konsole-1", "/Sessions/2"),
        identity=ProcessIdentity(pid=15102, start_time=1, tty="pts/3", exe="/opt/claude"),
        provider_name="claude",
        title="beta : claude",
        account_label="claude-work · dev@example.test",
        state=SessionState.WAITING_FOR_RESET,
        reset_at=NOW + timedelta(hours=1),
        quota=QuotaSnapshot(
            "claude",
            Availability.EXHAUSTED,
            "statusline",
            observed_at=NOW - timedelta(seconds=30),
            windows=(
                QuotaWindow("session", 100.0, NOW + timedelta(hours=3)),
                QuotaWindow("weekly", 76.4, NOW + timedelta(days=3)),
            ),
            note="from bridge",
        ),
    )


def _codex() -> SupervisedSession:
    return SupervisedSession(
        ref=SessionRef("konsole", "org.kde.konsole-1", "/Sessions/3"),
        identity=ProcessIdentity(pid=2201, start_time=1, tty="pts/4", exe="/opt/codex"),
        provider_name="codex",
        account_label="codex",
        state=SessionState.ACTIVE,
        observed_at=NOW - timedelta(seconds=1),
        observed_state="ACTIVE",
        matched_ids=("codex-working",),
        last_reason="quota-stale",
        decision_at=NOW - timedelta(seconds=2),
        quota=QuotaSnapshot(
            "codex",
            Availability.AVAILABLE,
            "app-server",
            observed_at=NOW,
            windows=(QuotaWindow("session", 12.0, NOW + timedelta(minutes=90)),),
        ),
    )


def _health() -> dict[str, ProviderHealth]:
    return {
        "openai": ProviderHealth("openai", HealthState.ONLINE, "ok", NOW - timedelta(seconds=5)),
        "anthropic": ProviderHealth(
            "anthropic", HealthState.DEGRADED, "partial", NOW - timedelta(seconds=12)
        ),
    }


_EVENTS = [
    "2026-09-05 19:59:58,000 INFO event=resume_sent provider=claude attempt=1",
    "2026-09-05 20:00:01,000 INFO event=approval_sent provider=claude",
]


def wide_text() -> str:
    return ui.render_status(
        [_claude(), _codex()],
        now=NOW,
        config=Config(mode=Mode.AUTO),
        last_event="resume sent",
        events=_EVENTS,
        history_length=1,
        activity=RunActivity(approvals=2, budget_restarts=1, capacity_recoveries=4, waits_armed=3),
        service_health=_health(),
        show_details=True,
        detail_index=3,
    )


def card_text() -> str:
    return ui.render_status(
        [_claude()],
        now=NOW,
        config=Config(
            mode=Mode.AUTO,
            scan_interval=2.0,
            policy=Policy(allow_codex_auto_resume=True),
        ),
        refresh_interval=5.0,
        paused=True,
        whip_badge="WHIP 2/5",
        auto_yes=True,
        redact_accounts=True,
        theme="amber",
        width=100,
        show_events=False,
        events=_EVENTS,
    )


def narrow_text() -> str:
    return ui.render_status(
        [_codex()],
        now=NOW,
        config=Config(mode=Mode.ASK),
        paused=True,
        whip_badge="WHIP 1/5",
        activity=RunActivity(approvals=1, waits_armed=2, budget_restarts=5),
        width=58,
    )


def help_text() -> str:
    return ui.render_status([], now=NOW, config=Config(), show_help=True, width=120)


def test_wide_dashboard_text() -> None:
    expected = [
        _top("Agent While True 9.9.9", 168),
        _box(
            "mode=auto   watching 2 session(s)   theme=dark   accounts=visible   every "
            "0.5s   capacity retry: ON",
            168,
        ),
        _box(
            "THIS RUN | Unblock actions: 7 | Approvals sent: 2 | Budget restarts: 1 "
            "verified | Capacity recoveries: 4 verified | Waits armed: 3",
            168,
        ),
        _box(
            "[A] auto-resume on limit: ON (Claude)   [y] auto-yes on permission prompts: "
            "OFF   waiting for approval: 0",
            168,
        ),
        _box(
            "2026-09-05 20:00:00  p hibernate  s suspend  w whip  y auto-yes  A "
            "auto-resume  + slower  - faster  e events  l history  r rescan  t theme  x "
            "redact  d details",
            168,
        ),
        _box("services=OpenAI: ONLINE (5s ago)   Anthropic: DEGRADED (12s ago; partial)", 168),
        _box("", 168),
        _box("SESSIONS", 168),
        _box(
            "ID  TYPE    PROFILE    ACCOUNT              STATE              PROMPT RESET "
            "5H USED/IN       WEEK USED/IN     QUOTA      QUOTA RESET  PID     SESSION",
            168,
        ),
        _box("─" * 164, 168),
        _box(
            "1   Claude  claude-wor dev@example.test     WAITING_FOR_RESET  21:00        "
            "[█████] 100% 3h  [████░]  76% 3d  EXHAUSTED  23:00        15102   beta : "
            "Claude",
            168,
        ),
        _box(
            "2   Codex   codex      -                    ACTIVE             -            "
            "[█░░░░]  12% 2h  -                AVAILABLE  -            2201    /Sessions/3",
            168,
        ),
        _box("", 168),
        _box("DETAIL 2/2 ([ / ] select; d hide)", 168),
        _box("Session: codex pts/4 PID 2201", 168),
        _box("Title: /Sessions/3", 168),
        _box("Profile: codex", 168),
        _box("Account: -", 168),
        _box(
            "Last decision: Quota evidence is too old; waiting for a fresh sample "
            "[quota-stale] (2s ago)",
            168,
        ),
        _box("Observation: 1s ago", 168),
        _box("Recognized state: ACTIVE", 168),
        _box("Patterns: codex-working", 168),
        _box(
            "Model policy: stay with same model; model dialogs stay manual unless an "
            "exact stay choice is tested.",
            168,
        ),
        _box("Paid choices: human only; never selected by automation.", 168),
        _box(
            "Capacity retry: ON; exact Codex capacity error only, fresh available quota, "
            "same model and bounded attempts required.",
            168,
        ),
        _box("Quota: AVAILABLE; source=app-server; age=0s ago", 168),
        _box("Quota detail: none", 168),
        _box("Exhausted windows (last sample): none reported", 168),
        _box("Next check: next scan (every 0.5s); continuation is not guaranteed", 168),
        _box("Cached evidence only; every action requires fresh policy and identity checks.", 168),
        _box("Last: resume sent", 168),
        _box("", 168),
        _box("HISTORY (last 1)", 168),
        _box("20:00:01 Permission answered once [event=approval_sent] provider=claude", 168),
        _bottom("p hibernate  s suspend  j/k scroll  g/G top/end  x redact  h help  q quit", 168),
    ]
    assert wide_text().split("\n") == expected


def test_card_dashboard_text() -> None:
    expected = [
        _top("Agent While True 9.9.9 — PAUSED: press s to resume — WHIP 2/5", 100),
        _box(
            "mode=full-auto PAUSED   watching 1 session(s)   theme=amber   "
            "accounts=redacted   every 5s",
            100,
        ),
        _box("RUN unblocks:0 approvals:0 budget:0 capacity:0 waits:0", 100),
        _box("[A]ON [y]ON/inert cap:ON/inert", 100),
        _box(
            "2026-09-05 20:00:00  p hibernate  s suspend  w whip  y auto-yes  A "
            "auto-resume  + slower  - fast",
            100,
        ),
        _box("er  e events  l history  r rescan  t theme  x redact  d details", 100),
        _box("", 100),
        _box("SESSIONS", 100),
        _box("SESSION 1/1", 100),
        _box("ID: 1", 100),
        _box("TYPE: Claude", 100),
        _box("PROFILE: claude", 100),
        _box("ACCOUNT: d…@e….test", 100),
        _box("STATE: WAITING_FOR_RESET", 100),
        _box("PROMPT RESET: 21:00", 100),
        _box("5H USED/IN: [█████] 100% 3h", 100),
        _box("WEEK USED/IN: [████░]  76% 3d", 100),
        _box("QUOTA: EXHAUSTED", 100),
        _box("QUOTA RESET: 23:00", 100),
        _box("PID: 15102", 100),
        _box("SESSION: beta : Claude", 100),
        _box("", 100),
        _bottom("p hibernate  s suspend  j/k scroll  g/G top/end  x redact  h help  q quit", 100),
    ]
    assert card_text().split("\n") == expected


def test_narrow_dashboard_text() -> None:
    expected = [
        _top("Agent While True 9.9.9 — PAUSED — WHIP 1/5", 58),
        _box("ASK PAUSED approvals:1 waits:2", 58),
        _box("RUN unblocks:6 budget:5 capacity:0", 58),
        _box("[A]ASK [y]OFF cap:ON/inert", 58),
        _box("2026-09-05 20:00:00  p hibernate  s suspend  w whip  y", 58),
        _box(" auto-yes  A auto-resume  + slower  - faster  e events", 58),
        _box("  l history  r rescan  t theme  x redact  d details", 58),
        _box("", 58),
        _box("SESSIONS", 58),
        _box("SESSION 1/1", 58),
        _box("ID: 1", 58),
        _box("TYPE: Codex", 58),
        _box("PROFILE: codex", 58),
        _box("ACCOUNT: -", 58),
        _box("STATE: ACTIVE", 58),
        _box("PROMPT RESET: -", 58),
        _box("5H USED/IN: [█░░░░]  12% 2h", 58),
        _box("WEEK USED/IN: -", 58),
        _box("QUOTA: AVAILABLE", 58),
        _box("QUOTA RESET: -", 58),
        _box("PID: 2201", 58),
        _box("SESSION: /Sessions/3", 58),
        _box("", 58),
        _bottom("p hibernate  s suspend  j/k scroll  h help  q quit", 58),
    ]
    assert narrow_text().split("\n") == expected


def test_help_dashboard_text() -> None:
    expected = [
        _top("Agent While True 9.9.9", 120),
        _box(
            "mode=ask   watching 0 session(s)   theme=dark   accounts=visible   every "
            "0.5s   capacity retry: ON/inert",
            120,
        ),
        _box("RUN unblocks:0 approvals:0 budget:0 capacity:0 waits:0", 120),
        _box(
            "[A] auto-resume on limit: ASK each   [y] auto-yes on permission prompts: "
            "OFF   waiting for approval: 0",
            120,
        ),
        _box(
            "2026-09-05 20:00:00  p hibernate  s suspend  w whip  y auto-yes  A "
            "auto-resume  + slower  - faster  e events  l hist",
            120,
        ),
        _box("ory  r rescan  t theme  x redact  d details", 120),
        _box("", 120),
        _box("SESSIONS", 120),
        _box("(nothing selected)", 120),
        _box("", 120),
        _box("", 120),
        _box("KEYS", 120),
        _box("- / +   refresh faster / slower (0.25, 0.5, 1, 2, 3, 5, 10, 30, 60s)", 120),
        _box(
            "A       toggle auto-resume on limit: observe <-> full-auto; full-auto opts "
            "in Codex continuation",
            120,
        ),
        _box(
            "p       hibernate: tell every Claude/Codex tab to stop now; skips only tabs "
            "showing a menu",
            120,
        ),
        _box("s       suspend/resume watching; suspended means no terminal or quota polling", 120),
        _box("r       rediscover Konsole sessions now", 120),
        _box("t       cycle dark, vivid, CGA, amber and plain themes", 120),
        _box("x       redact account e-mails and profile suffixes (claude-dmo -> claude)", 120),
        _box("e       show/hide persisted action history", 120),
        _box("l       cycle history length: 5, 10, 20, 50", 120),
        _box("d       show/hide resume explanation; [ / ] previous/next session", 120),
        _box(
            "w       crack the whip: one reminder to every Claude/Codex tab; busy tabs "
            "get it once their input box is free; five",
            120,
        ),
        _box("cracks a minute", 120),
        _box(
            "y       toggle auto-yes: answer the selected one-turn item on exact "
            "Claude/Codex prompts; approves tool use except d",
            120,
        ),
        _box("angerous or cut-off commands; on in full auto, not saved", 120),
        _box("j / k   scroll down/up; g / G jump to top/end", 120),
        _box("h / ?   close this help", 120),
        _box("q       quit cleanly", 120),
        _bottom("p hibernate  s suspend  j/k scroll  g/G top/end  x redact  h help  q quit", 120),
    ]
    assert help_text().split("\n") == expected
