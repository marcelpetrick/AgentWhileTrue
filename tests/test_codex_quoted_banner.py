# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Codex draws its own error cells at column 0; an indented one is a quotation."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from agent_while_true import providers
from tests import screens

NOW = datetime(2026, 12, 22, 12, 0, tzinfo=ZoneInfo("Europe/Berlin"))
COMPOSER = "\N{SINGLE RIGHT-POINTING ANGLE QUOTATION MARK} Ask Codex to do anything"
CAPACITY = "■ Selected model is at capacity. Please try a different model."
LIMIT = "■ You've hit your usage limit. Try again at 1:00 PM."
FOOTER = "  GPT-6.2-Sol medium · ~/repos/project · {title} · Main [default]"


def _codex(lines: list[str]):
    return providers.CODEX.recognise(lines, now=NOW)


@pytest.mark.parametrize("indent", [" ", "  ", "    "])
@pytest.mark.parametrize("intro", [["• The error was:", ""], []], ids=["reply", "bare"])
def test_an_indented_capacity_error_is_a_quotation(indent: str, intro: list[str]) -> None:
    result = _codex([*intro, indent + CAPACITY, "", COMPOSER, "  ? for shortcuts"])

    assert not result.capacity_prompt
    assert "codex/model-capacity" not in result.matched_ids
    assert _codex([CAPACITY, "", COMPOSER, "  ? for shortcuts"]).capacity_prompt


@pytest.mark.parametrize("indent", [" ", "  ", "    "])
@pytest.mark.parametrize("intro", [["• The banner reads:", ""], []], ids=["reply", "bare"])
def test_an_indented_limit_banner_is_a_quotation(indent: str, intro: list[str]) -> None:
    assert not _codex([*intro, indent + LIMIT, "", COMPOSER]).retry_prompt
    assert _codex([LIMIT, "", COMPOSER]).retry_prompt


def test_an_indented_banner_above_the_model_dialog_is_not_its_limit() -> None:
    screen = list(screens.CODEX_0_167_KEEP_MODEL_DIALOG)
    banner = next(index for index, line in enumerate(screen) if line.startswith("■"))
    assert _codex(screen).reset_at is not None
    screen[banner] = "  " + screen[banner]
    result = _codex(screen)

    assert result.keep_model_fingerprint
    assert result.reset_at is None


@pytest.mark.parametrize("title", ["Working through review", "Thinking", "What Ran last night"])
def test_activity_words_in_a_thread_title_keep_the_timed_continuation(title: str) -> None:
    result = _codex([LIMIT, "", COMPOSER, "", FOOTER.format(title=title)])

    assert result.composer_empty
    assert result.retry_prompt


def test_activity_words_in_the_directory_keep_the_timed_continuation() -> None:
    footer = "  GPT-6.2-Sol medium · ~/repos/Thinking"

    assert _codex([LIMIT, "", COMPOSER, "", footer]).retry_prompt


def test_working_output_between_banner_and_composer_still_refuses() -> None:
    for row in ("• Working (1s · esc to interrupt)", "  Working on it"):
        assert not _codex([LIMIT, "", row, "", COMPOSER]).retry_prompt
