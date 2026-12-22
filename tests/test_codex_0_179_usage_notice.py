# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Regressions for the 2026-12-22 02:39 Codex limit that was never continued.

Codex 0.179.0 hides its usage notice while a limit is reached and paints it
above the composer once the limit clears and another window is nearly spent. The
row separated the banner from the composer, so an armed continuation was refused
seconds after the reset it had waited for.
"""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from agent_while_true import providers
from agent_while_true.config import Config, Mode, Policy
from agent_while_true.quota import Availability, QuotaWindow
from agent_while_true.states import SessionState
from tests import screens
from tests.harness import build

BERLIN = ZoneInfo("Europe/Berlin")
SEEN = datetime(2026, 12, 22, 20, 50, tzinfo=BERLIN)
RESET = datetime(2026, 12, 22, 22, 9, tzinfo=BERLIN)
GLYPH = "\N{SINGLE RIGHT-POINTING ANGLE QUOTATION MARK}"
CLEARED = screens.CODEX_0_179_LIMIT_USAGE_NOTICE
NOTICE = next(i for i, line in enumerate(CLEARED) if "weekly limit" in line)
COMPOSER = NOTICE + 2
BLOCKED = [*CLEARED[:NOTICE], "", *CLEARED[NOTICE + 1 :]]
TERMINALS = "  2 background terminals running · /ps to view · /stop to close"


def _with(row: str) -> list[str]:
    return [*CLEARED[:NOTICE], row, *CLEARED[NOTICE + 1 :]]


def test_the_limit_stays_the_exact_retry_prompt_under_the_notice() -> None:
    result = providers.CODEX.recognise(CLEARED, now=SEEN)

    assert result.state is SessionState.LIMIT_BLOCKED
    assert result.retry_prompt
    assert result.composer_empty
    assert result.reset_at == RESET
    assert result.action is not None
    assert result.action.text == "continue"
    # The same prompt as before the notice appeared, not a new one.
    before = providers.CODEX.recognise(BLOCKED, now=SEEN)
    assert result.screen_fingerprint == before.screen_fingerprint


@pytest.mark.parametrize(
    "notice",
    [
        "⚠ weekly limit: 25% left",
        "⚠ weekly limit: only 2% left · /status",
        "⚠ weekly limit: only 2% left · resets at 12:00 PM on 21 Sep · /status",
        "⚠ weekly limit: 8% left · resets at 08:27 on 27 Dec · /status",
        "⚠ 5h limit: 8% left · resets at 1:00 PM · /status",
        "⚠ weekly 2% left",
        "⚠ 5h 8% left",
    ],
)
def test_every_width_of_the_notice_is_the_same_row(notice: str) -> None:
    assert providers.CODEX.recognise(_with(f"   {notice}"), now=SEEN).retry_prompt


def test_the_notice_above_the_background_terminals_row() -> None:
    screen = [*CLEARED[: NOTICE + 1], TERMINALS, "", *CLEARED[NOTICE + 1 :]]
    assert providers.CODEX.recognise(screen, now=SEEN).retry_prompt


@pytest.mark.parametrize(
    "row",
    [
        # A window that is itself spent contradicts the renewed budget.
        "   ⚠ weekly limit: only <1% left · /status",
        "   ⚠ 5h <1% left",
        # Provider spend is money, and other windows were never read.
        "   ⚠ monthly spend limit: 20% left · /status",
        "   ⚠ daily limit: 20% left · /status",
        # Anything reworded, extended or not right-aligned chrome.
        "⚠ weekly limit: 8% left · /status",
        "   ⚠ weekly limit: 8% left · /usage",
        "   ⚠ weekly limit: 8% left · /status · continue?",
        "   weekly limit: 8% left · /status",
        "   ⚠ weekly limit: 0% left · /status",
    ],
)
def test_any_other_row_above_the_composer_fails_closed(row: str) -> None:
    assert not providers.CODEX.recognise(_with(row), now=SEEN).retry_prompt


def test_a_draft_or_later_turn_under_the_notice_fails_closed() -> None:
    draft = list(CLEARED)
    draft[COMPOSER] = f"{GLYPH} continue please"
    later = [*CLEARED[:NOTICE], "", f"{GLYPH} continue", *CLEARED[NOTICE:]]
    for screen in (draft, later):
        assert not providers.CODEX.recognise(screen, now=SEEN).retry_prompt


def test_a_composer_on_the_first_row_has_no_notice() -> None:
    result = providers.CODEX.recognise(CLEARED[COMPOSER:], now=SEEN)
    assert result.state is SessionState.ACTIVE
    assert result.composer_empty


def _armed(tmp_path):
    kit = build(
        tmp_path,
        now=SEEN,
        config=Config(mode=Mode.AUTO, policy=Policy(allow_codex_auto_resume=True)),
    )
    info = kit.inspector.add_codex(1465769)
    ref = kit.terminal.add("/Sessions/1", shell_pid=100, foreground_pid=info.pid, screen=BLOCKED)
    kit.supervisor.select(ref, info.identity, "codex", "synthetic")
    quota = kit.quota["codex"]
    quota.availability = Availability.EXHAUSTED
    quota.windows = (QuotaWindow("session", 100.0, RESET),)
    quota.observed_at = SEEN
    kit.supervisor.tick()
    assert kit.sent == []
    kit.clock.advance((RESET - SEEN).total_seconds() + 3)
    kit.terminal.set_screen("/Sessions/1", CLEARED)
    return kit, quota


def test_the_armed_continuation_fires_once_the_notice_replaced_the_limit(tmp_path) -> None:
    kit, quota = _armed(tmp_path)
    quota.availability = Availability.AVAILABLE
    quota.windows = (
        QuotaWindow("session", 0.0, RESET + timedelta(hours=5)),
        QuotaWindow("weekly", 92.0, RESET + timedelta(days=5)),
    )
    quota.observed_at = kit.clock.wall
    kit.supervisor.tick()
    assert kit.sent == []  # the first delay after the reset still applies

    kit.clock.advance(60)
    quota.observed_at = kit.clock.wall
    kit.supervisor.tick()
    kit.supervisor.tick()
    assert len(kit.sent) == 1


def test_a_spent_weekly_window_still_refuses_after_the_five_hour_reset(tmp_path) -> None:
    kit, quota = _armed(tmp_path)
    quota.windows = (QuotaWindow("weekly", 100.0, RESET + timedelta(days=5)),)
    kit.clock.advance(60)
    quota.observed_at = kit.clock.wall
    decision = kit.supervisor.tick()[0]
    assert decision.reason == "other-limit-still-exhausted:weekly"
    assert kit.sent == []
