# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A banner that wraps between its clock and AM/PM keeps its printed reset."""

import re
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from agent_while_true import providers
from agent_while_true.providers.base import PromptKind, PromptPattern, _matched_text

BERLIN = ZoneInfo("Europe/Berlin")
NOW = datetime(2026, 12, 21, 14, 56, tzinfo=BERLIN)
COMPOSER = ["", "\N{SINGLE RIGHT-POINTING ANGLE QUOTATION MARK} "]
AFTERNOON = datetime(2026, 12, 21, 15, 36, tzinfo=BERLIN)
TRY_AGAIN = PromptPattern(
    id="p",
    provider="t",
    kind=PromptKind.LIMIT_BLOCKED,
    all_of=(re.compile("try again at", re.IGNORECASE),),
)


@pytest.mark.parametrize(
    ("banner", "reset"),
    [
        (["■ You've hit your usage limit. Try again at 3:36", "PM."], AFTERNOON),
        (["■ You've hit your usage limit. Try again at 3:36  ", "  PM."], AFTERNOON),
        (["■ You've hit your usage limit. Try", "again at 3:36", "PM."], AFTERNOON),
        (["■ You've hit your usage limit.", "Try again at 3:36", "PM."], AFTERNOON),
        (
            ["■ You've hit your usage limit. Try again at Dec 22nd, 2026 9:00", "PM."],
            datetime(2026, 12, 22, 21, 0, tzinfo=BERLIN),
        ),
    ],
    ids=["one-row", "padded", "phrase-wrapped-too", "headline-row", "dated"],
)
def test_a_meridiem_on_the_next_row_belongs_to_the_clock(
    banner: list[str], reset: datetime
) -> None:
    result = providers.CODEX.recognise([*banner, *COMPOSER], now=NOW)

    assert result.retry_prompt
    assert result.reset_at == reset
    # The supervisor anchors the reset from the match text, so it must agree.
    hint = next(match for match in result.matches if match.id == "codex/try-again-at")
    assert "PM" in hint.line


def test_midnight_wrapped_before_its_meridiem_is_not_noon() -> None:
    banner = ["■ You've hit your usage limit. Try", "again at 12:30", "AM."]
    result = providers.CODEX.recognise([*banner, *COMPOSER], now=NOW)

    assert result.reset_at == datetime(2026, 12, 21, 0, 30, tzinfo=BERLIN)


@pytest.mark.parametrize("following", ["amber lights", "PMs reply", "credits or", ""])
def test_only_a_whole_meridiem_word_is_joined(following: str) -> None:
    line, _ = _matched_text(["Try again at 15:36", following], TRY_AGAIN)

    assert line == "Try again at 15:36"


def test_a_clock_with_its_meridiem_is_never_extended() -> None:
    line, context = _matched_text(["Try again at 3:36 AM", "PM shift"], TRY_AGAIN)

    assert line == "Try again at 3:36 AM"
    assert context == "Try again at 3:36 AM PM shift"
