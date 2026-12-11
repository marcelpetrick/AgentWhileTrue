# SPDX-FileCopyrightText: 2026 Marcel Petrick
# SPDX-License-Identifier: GPL-3.0-or-later
"""Claude Code 2.1.341 asks for Enter once its usage limit resets (live 2026-12-11).

The affordance reads "∷ Usage limit has reset · enter to continue" without the
older "press". The watcher read the tab as LIMIT_BLOCKED with no action, so the
agent waited for hours although Claude itself said the window had reopened.
"""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from agent_while_true import providers
from agent_while_true.config import Config, Mode, Policy
from agent_while_true.providers.base import ActionKind
from agent_while_true.quota import Availability
from agent_while_true.states import SessionState
from tests import screens
from tests.harness import build

BERLIN = ZoneInfo("Europe/Berlin")
SCREEN = screens.CLAUDE_2_1_341_RESET_ENTER
NOW = datetime(2026, 12, 11, 10, 15, tzinfo=BERLIN)
READY = SCREEN.index("\u2237 Usage limit has reset · enter to continue")


def test_reset_affordance_is_ready_to_resume_with_a_bare_enter() -> None:
    result = providers.CLAUDE.recognise(SCREEN, now=NOW)

    assert result.state is SessionState.READY_TO_RESUME
    assert "claude/ready-press-enter" in result.matched_ids
    assert result.action is not None
    assert result.action.kind is ActionKind.ENTER
    assert not result.vetoes
    assert result.blocked_scopes


@pytest.mark.parametrize(
    "line",
    [
        "\u2237 Usage limit has reset · enter to continue now",
        "\u2237 Usage limit has reset · type enter to continue",
        "Note: Usage limit has reset · enter to continue",
        "\u2237 Usage limit has reset",
        "\u2234 Usage limit has reset · enter to continue",
    ],
)
def test_only_the_exact_affordance_line_is_ready(line: str) -> None:
    screen = [*SCREEN[:READY], line, *SCREEN[READY + 1 :]]

    assert providers.CLAUDE.recognise(screen, now=NOW).state is not SessionState.READY_TO_RESUME


def _watch(tmp_path, screen: list[str]):
    kit = build(tmp_path, now=NOW, config=Config(mode=Mode.AUTO, policy=Policy()))
    info = kit.inspector.add_claude(4242)
    ref = kit.terminal.add("/Sessions/1", shell_pid=100, foreground_pid=info.pid, screen=screen)
    kit.supervisor.select(ref, info.identity, "claude", "synthetic")
    kit.quota["claude"].availability = Availability.UNKNOWN
    return kit, kit.supervisor.sessions[ref.key()]


def test_fresh_watcher_presses_enter_once_on_the_same_turn_banner(tmp_path) -> None:
    # A restarted watcher never saw the limit happen, but Claude's own 5-hour
    # banner in the same turn is the limit this affordance answers.
    kit, session = _watch(tmp_path, SCREEN)

    kit.supervisor.tick()

    assert len(kit.sent) == 1
    assert kit.sent[0][1] == "\r"
    assert session.last_reason != "ready-without-preceding-limit"


def test_affordance_without_a_limit_in_its_turn_still_needs_a_seen_limit(tmp_path) -> None:
    screen = ["● Done.", "", *SCREEN[READY:]]
    kit, session = _watch(tmp_path, screen)

    kit.supervisor.tick()

    assert kit.sent == []
    assert session.last_reason == "ready-without-preceding-limit"
