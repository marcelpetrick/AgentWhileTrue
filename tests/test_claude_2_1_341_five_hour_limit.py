# SPDX-FileCopyrightText: 2026 Marcel Petrick
# SPDX-License-Identifier: GPL-3.0-or-later
"""Claude Code 2.1.341 renamed the session window "5-hour" (live 2026-12-10).

The banner sat above an empty composer past its 2pm reset and the watcher read
the tab as working, so no timed continue was ever planned.
"""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from agent_while_true import providers
from agent_while_true.config import Config, Mode, Policy
from agent_while_true.providers.timeparse import parse_reset
from agent_while_true.quota import Availability
from agent_while_true.states import SessionState
from tests import screens
from tests.harness import build

BERLIN = ZoneInfo("Europe/Berlin")
SCREEN = screens.CLAUDE_2_1_341_FIVE_HOUR_LIMIT
BEFORE = datetime(2026, 12, 10, 13, 29, tzinfo=BERLIN)
RESET = datetime(2026, 12, 10, 14, 0, tzinfo=BERLIN)
LATE = datetime(2026, 12, 10, 14, 25, tzinfo=BERLIN)


@pytest.mark.parametrize("now", [BEFORE, LATE], ids=["before-reset", "first-seen-after-reset"])
@pytest.mark.parametrize(
    "screen",
    [SCREEN, screens.CLAUDE_2_1_341_FIVE_HOUR_LIMIT_CACHE_COLD],
    ids=["fresh", "cache-cold-hint"],
)
def test_five_hour_banner_is_the_exact_limit_composer(screen: list[str], now: datetime) -> None:
    result = providers.CLAUDE.recognise(screen, now=now)

    assert result.state is SessionState.LIMIT_BLOCKED
    assert "claude/limit-session" in result.matched_ids
    assert result.retry_prompt
    assert result.reset_at == RESET
    assert result.action is not None
    assert result.action.text == "continue"
    assert not result.vetoes


@pytest.mark.parametrize(
    "row",
    [
        "~113k uncached · /clear to start fresh · /extra-usage",
        "~113k uncached · /usage-credits to keep going",
        "113k uncached",
        "~113k uncached and more text",
    ],
)
def test_only_the_exact_cache_hint_is_accepted(row: str) -> None:
    screen = [*SCREEN[:2], "    " + row, *SCREEN[3:]]

    assert not providers.CLAUDE.recognise(screen, now=LATE).retry_prompt


def test_weekly_bare_clock_seen_after_it_passed_still_rolls_forward() -> None:
    weekly = [line.replace("5-hour limit", "weekly limit") for line in SCREEN]

    result = providers.CLAUDE.recognise(weekly, now=LATE)

    assert result.retry_prompt
    assert result.reset_at == RESET + timedelta(days=1)


def test_unknown_limit_kind_reads_blocked_and_stays_manual() -> None:
    unknown = [line.replace("5-hour limit", "4-hour limit") for line in SCREEN]

    result = providers.CLAUDE.recognise(unknown, now=LATE)

    assert result.state is SessionState.LIMIT_BLOCKED
    assert result.matched_ids == ("claude/limit-unknown",)
    assert not result.retry_prompt
    assert result.action is None


@pytest.mark.parametrize(
    "text",
    [
        "You've hit your monthly spend limit",
        "You've hit your usage credit limit",
        "You've hit your org's monthly usage limit",
        "You've reached your Fable limit for this week",
    ],
)
def test_known_caps_do_not_count_as_unknown_limits(text: str) -> None:
    result = providers.CLAUDE.recognise([f"  \u23bf  {text}"], now=LATE)

    assert "claude/limit-unknown" not in result.matched_ids


def test_horizon_keeps_a_recently_passed_clock_in_the_past() -> None:
    five = timedelta(hours=6)

    assert parse_reset("resets 2pm", LATE, horizon=five) == RESET
    assert parse_reset("resets 2pm", LATE) == RESET + timedelta(days=1)
    nine_thirty = datetime(2026, 12, 11, 9, 30, tzinfo=BERLIN)
    assert parse_reset("resets 2pm", nine_thirty, horizon=five) == RESET + timedelta(days=1)


def test_watcher_first_seeing_a_passed_reset_types_continue(tmp_path) -> None:
    kit = build(tmp_path, now=LATE, config=Config(mode=Mode.AUTO, policy=Policy()))
    info = kit.inspector.add_claude(4242)
    ref = kit.terminal.add("/Sessions/1", shell_pid=100, foreground_pid=info.pid, screen=SCREEN)
    kit.supervisor.select(ref, info.identity, "claude", "synthetic")
    kit.quota["claude"].availability = Availability.UNKNOWN
    session = kit.supervisor.sessions[ref.key()]

    kit.supervisor.tick()
    assert session.reset_at == RESET
    kit.clock.advance(kit.supervisor.config.retry_schedule[0])
    kit.supervisor.tick()

    assert len(kit.sent) == 1
    assert "continue" in kit.sent[0][1]
