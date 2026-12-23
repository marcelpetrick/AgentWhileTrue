# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A timed continuation is anchored to the reset its own banner prints."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from agent_while_true import providers
from agent_while_true.providers.timeparse import parse_reset

BERLIN = ZoneInfo("Europe/Berlin")
NOW = datetime(2026, 12, 22, 12, 0, tzinfo=BERLIN)
RESET = datetime(2026, 12, 22, 23, 0, tzinfo=BERLIN)
COMPOSER = "\N{SINGLE RIGHT-POINTING ANGLE QUOTATION MARK} Ask Codex to do anything"
ONE_ROW = ["■ You've hit your usage limit. Try again at 11:00 PM."]
WRAPPED = [
    "■ You've hit your usage limit. Visit",
    "https://chatgpt.com/codex/settings/usage to purchase more credits or try",
    "again at 11:00 PM.",
]


def _footer(title: str) -> str:
    return f"  GPT-6.2-Sol medium · ~/repos/project · {title} · Main [default]"


def _hint(result):
    return next(match for match in result.matches if match.id == "codex/try-again-at")


def _read(lines: list[str]):
    return providers.CODEX.recognise(lines, now=NOW)


@pytest.mark.parametrize("banner", [ONE_ROW, WRAPPED], ids=["one-row", "wrapped"])
@pytest.mark.parametrize(
    ("above", "title"),
    [
        ([], "Handle try again at 9:00 AM"),
        ([], "Fix try again at parsing"),
        ([], "You've hit your usage limit until 9:00 AM"),
        (["  The log says: try again at 9:00 AM", ""], "Main work"),
    ],
    ids=["clock-in-title", "words-in-title", "headline-in-title", "quoted-above"],
)
def test_only_the_banner_supplies_the_reset(
    banner: list[str], above: list[str], title: str
) -> None:
    result = _read([*above, *banner, "", COMPOSER, "", _footer(title)])
    hint = _hint(result)

    assert result.retry_prompt
    assert result.reset_at == RESET
    # The supervisor anchors the trial by parsing this text again.
    assert (parse_reset(hint.line, NOW) or parse_reset(hint.context, NOW)) == RESET


@pytest.mark.parametrize("banner", [ONE_ROW, WRAPPED], ids=["one-row", "wrapped"])
def test_a_title_does_not_change_the_text_an_episode_is_keyed_by(banner: list[str]) -> None:
    plain = _hint(_read([*banner, "", COMPOSER]))
    titled = _hint(_read([*banner, "", COMPOSER, "", _footer("Handle try again at 9:00 AM")]))

    assert (titled.line, titled.context) == (plain.line, plain.context)


def test_a_banner_with_an_impossible_clock_gets_no_reset_from_the_title() -> None:
    banner = "■ You've hit your usage limit. Try again at 13:99 PM."
    result = _read([banner, "", COMPOSER, "", _footer("Handle try again at 9:00 AM")])

    assert not result.retry_prompt
    assert result.reset_at is None
