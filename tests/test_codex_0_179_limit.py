# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Regressions for the 2026-12-21 Codex CLI 0.179.0 limit left unrecognised.

The exact limit composer read as an active session: a background-terminals
row, the composer's blank padding and a status line wrapped before a separator
kept the banner out of the live window and the composer from reading empty.
"""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from agent_while_true import providers
from agent_while_true.states import SessionState
from tests import screens

GLYPH = "\N{SINGLE RIGHT-POINTING ANGLE QUOTATION MARK}"
BERLIN = ZoneInfo("Europe/Berlin")
SEEN = datetime(2026, 12, 21, 15, 58, tzinfo=BERLIN)
RESET = datetime(2026, 12, 21, 16, 36, tzinfo=BERLIN)
SCREEN = screens.CODEX_0_179_LIMIT_BACKGROUND_TERMINALS
TERMINALS = next(i for i, line in enumerate(SCREEN) if "background terminals" in line)
STATUS = next(i for i, line in enumerate(SCREEN) if "0.179.0" in line)


def test_live_0_179_limit_is_the_exact_retry_prompt() -> None:
    result = providers.CODEX.recognise(SCREEN, now=SEEN)

    assert result.state is SessionState.LIMIT_BLOCKED
    assert result.retry_prompt
    assert result.composer_empty
    assert result.input_ready
    assert result.reset_at == RESET
    assert result.action is not None
    assert result.action.text == "continue"


@pytest.mark.parametrize("count", ["1 background terminal", "12 background terminals"])
def test_any_terminal_count_is_the_same_row(count: str) -> None:
    screen = list(SCREEN)
    screen[TERMINALS] = SCREEN[TERMINALS].replace("2 background terminals", count)
    assert providers.CODEX.recognise(screen, now=SEEN).retry_prompt


def test_without_background_terminals_the_padded_composer_is_exact() -> None:
    screen = [*SCREEN[:TERMINALS], *SCREEN[TERMINALS + 2 :]]
    assert providers.CODEX.recognise(screen, now=SEEN).retry_prompt


def test_the_idle_composer_with_the_new_status_line_reads_empty() -> None:
    screen = ["• Ran cargo test", "", *SCREEN[TERMINALS:]]
    result = providers.CODEX.recognise(screen, now=SEEN)
    assert result.state is SessionState.ACTIVE
    assert result.composer_empty


@pytest.mark.parametrize(
    ("row", "replacement"),
    [
        # A reworded or extended terminals row is not the observed one.
        (TERMINALS, "  2 background terminals running · /ps to view"),
        (TERMINALS, "  2 background terminals running · /ps to view · /stop to close · now"),
        (TERMINALS, "  2 background terminals running · try again at 5:00 PM"),
        (TERMINALS, "2 background terminals running · /ps to view · /stop to close"),
        # A draft in the composer is still a draft.
        (TERMINALS + 3, f"{GLYPH} continue please"),
        # An unobserved agent label or extra text after the status line.
        (STATUS + 1, SCREEN[STATUS + 1].replace("Main [default]", "Worker [default]")),
        (STATUS + 1, SCREEN[STATUS + 1] + " · extra"),
    ],
)
def test_anything_unobserved_fails_closed(row: int, replacement: str) -> None:
    screen = list(SCREEN)
    screen[row] = replacement
    assert not providers.CODEX.recognise(screen, now=SEEN).retry_prompt


def test_a_message_between_banner_and_terminals_row_is_a_later_turn() -> None:
    screen = list(SCREEN)
    screen[TERMINALS - 1 : TERMINALS - 1] = [f"{GLYPH} continue", ""]
    assert not providers.CODEX.recognise(screen, now=SEEN).retry_prompt


def test_the_terminals_row_must_stand_apart_from_the_banner() -> None:
    screen = list(SCREEN)
    del screen[TERMINALS - 1]
    assert not providers.CODEX.recognise(screen, now=SEEN).retry_prompt
