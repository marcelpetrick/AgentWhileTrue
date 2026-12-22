# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Claude's wait menu is armed only when it is the last thing on the screen."""

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from agent_while_true.providers import CLAUDE
from agent_while_true.providers.base import ActionKind
from agent_while_true.quota import Availability
from agent_while_true.states import SessionState
from tests import harness, screens

NOW = datetime(2026, 12, 22, 12, 0, tzinfo=ZoneInfo("Europe/Berlin"))
GLYPH = "\N{HEAVY RIGHT-POINTING ANGLE QUOTATION MARK ORNAMENT}"
RULE = "─" * 40
MENU = screens.CLAUDE_LIMIT_MENU
QUOTED = ["● The fixture contains:", *MENU[1:], "", RULE, f"{GLYPH} ", RULE]
ITEM_ONE = next(index for index, line in enumerate(MENU) if "1. Stop" in line)


def _with(index: int, *rows: str) -> list[str]:
    return [*MENU[:index], *rows, *MENU[index + 1 :]]


@pytest.mark.parametrize(
    "menu",
    [
        screens.CLAUDE_LIMIT_MENU,
        screens.CLAUDE_LIMIT_MENU_SHORTLY,
        screens.CLAUDE_LIMIT_MENU_WITH_CREDIT_LINKS,
        screens.CLAUDE_LIMIT_MENU_WITHOUT_BANNER,
        [*screens.CLAUDE_LIMIT_MENU, "", "   "],
        _with(ITEM_ONE + 1, "     2. Wait here, then continue automatically at Oct 3, 7pm"),
        [line.replace("Wait here", "Wait\u00a0here") for line in MENU],
    ],
    ids=["timed", "shortly", "credit-links", "no-banner", "padded", "dated", "nbsp"],
)
def test_the_exact_menu_at_the_bottom_proposes_its_wait(menu: list[str]) -> None:
    action = CLAUDE.recognise(menu, now=NOW).action

    assert action is not None
    assert action.kind is ActionKind.ARROW_DOWN_THEN_ENTER


@pytest.mark.parametrize(
    "screen",
    [
        QUOTED,
        [*MENU, "  A status row that was never observed here."],
        _with(ITEM_ONE, f"   {GLYPH} 1. Stop and wait for limit to reset, or not"),
        _with(ITEM_ONE, MENU[ITEM_ONE], "     Another row"),
        _with(ITEM_ONE + 1, "     2. Wait here, then continue automatically and buy credits"),
        _with(ITEM_ONE + 2, "     3. Upgrade your plan now"),
        _with(ITEM_ONE + 2),
        _with(ITEM_ONE + 2, "     3. Upgrade your plan", "     4. Something else"),
        [*MENU[:-1], "   Enter to confirm · Esc to cancel · Tab to switch"],
        ["● " + " ".join(line.strip() for line in MENU)],
    ],
    ids=[
        "quoted-above-the-composer",
        "row-below-the-footer",
        "reworded-item-one",
        "row-inside-the-menu",
        "reworded-item-two",
        "reworded-item-three",
        "item-three-missing",
        "fourth-item",
        "reworded-footer",
        "one-line-of-prose",
    ],
)
def test_the_menu_words_anywhere_else_propose_nothing(screen: list[str]) -> None:
    result = CLAUDE.recognise(screen, now=NOW)

    assert result.action is None
    # Still a blocked screen: only the keypress is withheld.
    assert result.state is SessionState.LIMIT_BLOCKED


def test_full_auto_types_nothing_into_a_quoted_menu(tmp_path: Path) -> None:
    kit = harness.build(tmp_path)
    info = kit.inspector.add_claude(4101)
    ref = kit.terminal.add("/Sessions/1", shell_pid=100, foreground_pid=info.pid, screen=QUOTED)
    kit.supervisor.select(ref, info.identity, "claude", "quoted menu")
    kit.quota["claude"].availability = Availability.EXHAUSTED

    kit.supervisor.tick()

    assert kit.sent == []
