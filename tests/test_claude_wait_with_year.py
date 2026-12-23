# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Claude adds the year to a reset that falls in the next one."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from agent_while_true.providers import CLAUDE
from agent_while_true.providers.base import ActionKind
from tests import screens

NOW = datetime(2026, 12, 29, 12, 0, tzinfo=ZoneInfo("Europe/Berlin"))


@pytest.mark.parametrize("when", ["Jan 2, 2027, 7pm", "Jan 2, 2027, 6:50pm", "Jan 2, 7pm", "7pm"])
def test_an_armed_wait_into_the_next_year_stands_down(when: str) -> None:
    result = CLAUDE.recognise(
        ["● Waiting.", f"  ⚠ Continuing automatically at {when} · esc to cancel"], now=NOW
    )

    assert "provider-resumes-itself:claude/self-healing-timed" in result.vetoes


def _menu(when: str) -> list[str]:
    return [
        f"     2. Wait here, then continue automatically at {when}"
        if "2. Wait here" in line
        else line
        for line in screens.CLAUDE_LIMIT_MENU
    ]


def test_the_exact_menu_with_a_year_arms_the_wait() -> None:
    action = CLAUDE.recognise(_menu("Jan 2, 2027, 7pm"), now=NOW).action

    assert action is not None
    assert action.kind is ActionKind.ARROW_DOWN_THEN_ENTER


@pytest.mark.parametrize("when", ["Jan 2, 2027", "2027, 7pm", "Jan 2, 27, 7pm", "2027-01-02 7pm"])
def test_another_date_format_leaves_the_menu_manual(when: str) -> None:
    assert CLAUDE.recognise(_menu(when), now=NOW).action is None
