# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Pin which screen line a matched pattern reports and how its reset is derived."""

import re
from datetime import datetime
from zoneinfo import ZoneInfo

from agent_while_true.providers import base
from agent_while_true.providers.base import (
    PromptKind,
    PromptMatch,
    PromptPattern,
    ProviderAdapter,
)

BERLIN = ZoneInfo("Europe/Berlin")


def _pattern(regex: str, kind: PromptKind = PromptKind.LIMIT_BLOCKED) -> PromptPattern:
    return PromptPattern(id="p", provider="t", kind=kind, all_of=(re.compile(regex),))


def test_a_match_on_the_last_line_has_no_successor() -> None:
    lines = ["one", "two", "limit hit at 8pm"]
    assert base._matched_text(lines, _pattern("limit hit")) == (
        "limit hit at 8pm",
        "limit hit at 8pm",
    )


def test_a_match_on_the_second_last_line_takes_the_last_as_successor() -> None:
    lines = ["one", "limit hit   ", "  at 8pm  "]
    assert base._matched_text(lines, _pattern("limit hit")) == (
        "limit hit   ",
        "limit hit at 8pm",
    )


def test_the_latest_matching_line_wins() -> None:
    lines = ["limit hit early", "x", "limit hit late", "y"]
    assert base._matched_text(lines, _pattern("limit hit")) == (
        "limit hit late",
        "limit hit late y",
    )


def test_a_phrase_wrapped_over_the_last_two_lines_is_joined() -> None:
    lines = ["head", "or try   ", "  again at 3:37 AM."]
    assert base._matched_text(lines, _pattern("or try again")) == (
        "or try again at 3:37 AM.",
        "or try again at 3:37 AM.",
    )


def test_every_adjacent_pair_is_tried_for_a_wrapped_phrase() -> None:
    lines = ["a", "b", "or try", "again", "c"]
    assert base._matched_text(lines, _pattern("or try again")) == ("or try again", "or try again")


def test_no_match_reports_empty_text() -> None:
    assert base._matched_text(["a", "b"], _pattern("zzz")) == ("", "")


def test_reset_derivation_skips_uninteresting_matches_and_rolls_by_default() -> None:
    now = datetime(2026, 9, 10, 21, 0, tzinfo=BERLIN)
    matches = (
        PromptMatch(_pattern("x", PromptKind.APPROVAL_REQUESTED), "resets 9:30pm", ""),
        PromptMatch(_pattern("y"), "resets 8:10pm", ""),
    )
    assert ProviderAdapter._derive_reset(matches, now=now) == datetime(
        2026, 9, 11, 20, 10, tzinfo=BERLIN
    )
    assert ProviderAdapter._derive_reset(matches, now=now, same_day=True) == datetime(
        2026, 9, 10, 20, 10, tzinfo=BERLIN
    )
