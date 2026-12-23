# SPDX-FileCopyrightText: 2026 Marcel Petrick
# SPDX-License-Identifier: GPL-3.0-or-later
"""Claude: multi-line drafts at the reset prompt, late clocks, agent-panel rows."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from agent_while_true import providers
from agent_while_true.config import Config, Mode, Policy
from agent_while_true.providers.base import ActionKind
from agent_while_true.providers.timeparse import parse_reset
from agent_while_true.quota import Availability
from agent_while_true.states import SessionState
from tests import screens
from tests.harness import build

BERLIN = ZoneInfo("Europe/Berlin")
HORIZON = timedelta(hours=6)

RESET_ENTER = screens.CLAUDE_2_1_341_RESET_ENTER
RESET_ENTER_NOW = datetime(2026, 12, 11, 10, 15, tzinfo=BERLIN)
CURSOR = RESET_ENTER.index("\u276f\u00a0")
DRAFT_ROW = screens.CLAUDE_DRAFT_AFTER_NEWLINE[3]

MIDNIGHT = datetime(2026, 12, 11, 0, 20, tzinfo=BERLIN)
LATE_RESET = datetime(2026, 12, 10, 23, 50, tzinfo=BERLIN)

LIMIT = screens.CLAUDE_LIMIT_COMPOSER
LIMIT_SEEN = datetime(2026, 11, 10, 19, 32, tzinfo=BERLIN)
LIMIT_RESET = datetime(2026, 11, 10, 20, 10, tzinfo=BERLIN)
PANELS = [
    pytest.param(screens.CLAUDE_2_1_292_AGENT_PANEL[-3:], id="main-selected"),
    pytest.param(screens.CLAUDE_2_1_292_AGENT_PANEL_MANY[-6:], id="agent-selected"),
]


def _watch(tmp_path, screen: list[str], now: datetime):
    kit = build(tmp_path, now=now, config=Config(mode=Mode.AUTO, policy=Policy()))
    info = kit.inspector.add_claude(4242)
    ref = kit.terminal.add("/Sessions/1", shell_pid=100, foreground_pid=info.pid, screen=screen)
    kit.supervisor.select(ref, info.identity, "claude", "synthetic")
    kit.quota["claude"].availability = Availability.UNKNOWN
    return kit, kit.supervisor.sessions[ref.key()]


@pytest.mark.parametrize(
    "draft",
    [
        pytest.param([DRAFT_ROW], id="one-row"),
        pytest.param(["", DRAFT_ROW], id="blank-row-first"),
        pytest.param([DRAFT_ROW] * 8, id="taller-than-the-composer-window"),
        pytest.param([DRAFT_ROW, "  \u276f"], id="row-that-is-only-the-glyph"),
    ],
)
def test_multi_line_draft_at_the_reset_prompt_gets_no_enter(tmp_path, draft: list[str]) -> None:
    screen = [*RESET_ENTER[: CURSOR + 1], *draft, *RESET_ENTER[CURSOR + 1 :]]

    result = providers.CLAUDE.recognise(screen, now=RESET_ENTER_NOW)
    assert result.state is SessionState.READY_TO_RESUME
    assert result.action is None

    kit, session = _watch(tmp_path, screen, RESET_ENTER_NOW)
    kit.supervisor.tick()
    assert kit.sent == []
    assert session.last_reason == "no-unambiguous-action-for-prompt"


@pytest.mark.parametrize(
    "screen",
    [
        pytest.param(RESET_ENTER, id="framed"),
        pytest.param(screens.CLAUDE_READY_TO_RESUME, id="unframed"),
    ],
)
def test_reset_prompt_without_a_draft_still_gets_one_enter(tmp_path, screen: list[str]) -> None:
    result = providers.CLAUDE.recognise(screen, now=RESET_ENTER_NOW)
    assert result.action is not None
    assert result.action.kind is ActionKind.ENTER

    kit, session = _watch(tmp_path, screen, RESET_ENTER_NOW)
    session.limit_seen = True  # the unframed prompt is a turn without its banner
    kit.supervisor.tick()
    assert [text for _, text in kit.sent] == ["\r"]


def test_clock_beyond_the_horizon_names_yesterdays_reset() -> None:
    assert parse_reset("resets 11:50pm", MIDNIGHT, horizon=HORIZON) == LATE_RESET
    assert parse_reset("resets 11:50pm", MIDNIGHT) == LATE_RESET + timedelta(days=1)


def test_clock_within_the_horizon_is_still_ahead_today() -> None:
    at_horizon = datetime(2026, 12, 11, 6, 20, tzinfo=BERLIN)

    assert parse_reset("resets 6:20am", MIDNIGHT, horizon=HORIZON) == at_horizon
    assert parse_reset("resets 6:21am", MIDNIGHT, horizon=HORIZON) == (
        at_horizon + timedelta(minutes=1) - timedelta(days=1)
    )


def test_watcher_first_seeing_last_evenings_reset_types_continue(tmp_path) -> None:
    screen = [
        line.replace("resets 2pm", "resets 11:50pm")
        for line in screens.CLAUDE_2_1_341_FIVE_HOUR_LIMIT
    ]
    kit, session = _watch(tmp_path, screen, MIDNIGHT)

    kit.supervisor.tick()
    assert session.reset_at == LATE_RESET
    kit.clock.advance(kit.supervisor.config.retry_schedule[0])
    kit.supervisor.tick()

    assert len(kit.sent) == 1
    assert "continue" in kit.sent[0][1]


@pytest.mark.parametrize("panel", PANELS)
def test_agent_panel_below_a_limit_is_not_working_output(panel: list[str]) -> None:
    result = providers.CLAUDE.recognise([*LIMIT, *panel], now=LIMIT_SEEN)

    assert not result.active_evidence
    assert result.action is None


@pytest.mark.parametrize(
    "screen", [screens.CLAUDE_2_1_292_AGENT_PANEL, screens.CLAUDE_2_1_292_AGENT_PANEL_MANY]
)
def test_assistant_output_above_the_agent_panel_still_counts(screen: list[str]) -> None:
    assert providers.CLAUDE.recognise([*screen, ""], now=LIMIT_SEEN).active_evidence


@pytest.mark.parametrize("panel", PANELS)
def test_agent_panel_below_a_limit_does_not_complete_the_retry(tmp_path, panel: list[str]) -> None:
    kit, session = _watch(tmp_path, LIMIT, LIMIT_SEEN)
    kit.supervisor.tick()
    first = LIMIT_RESET + timedelta(seconds=kit.supervisor.config.retry_schedule[0])
    kit.clock.advance((first - kit.clock.wall).total_seconds())
    kit.supervisor.tick()
    assert len(kit.sent) == 1
    key = session.retry_episode_key

    kit.terminal.set_screen("/Sessions/1", [*LIMIT, *panel])
    for delay in (1, 3, 1):
        kit.clock.advance(delay)
        kit.supervisor.tick()

    assert kit.supervisor.activity.budget_restarts == 0
    episode = kit.supervisor.store.get_episode(key)
    assert not episode.completed
    assert episode.attempts == 1
    assert episode.next_retry_at
    assert session.reset_anchor == LIMIT_RESET
    assert len(kit.sent) == 1
