# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A Codex box auto-yes may not answer is still shown as a pending permission."""

from datetime import UTC, datetime

import pytest

from agent_while_true import providers
from agent_while_true.states import SessionState
from tests import screens

NOW = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)
LIMIT = ["■ You've hit your usage limit. Try again at 1:00 PM.", "", "• Ran tests", ""]
EDITS = [screens.CODEX_APPROVAL_PATCH_0_173_0, screens.CODEX_APPROVAL_PATCH_0_162_1]


def _read(lines: list[str]):
    return providers.CODEX.recognise(lines, now=NOW)


def _assert_manual(result) -> None:
    assert result.state is SessionState.APPROVAL_PENDING
    assert result.reset_at is None
    assert result.action is None
    assert not result.approval_prompt
    assert not result.approval_fingerprint
    assert not result.input_ready


def test_an_old_limit_above_a_clipped_box_does_not_hide_the_permission() -> None:
    _assert_manual(_read([*LIMIT, *screens.CODEX_APPROVAL_EXEC_CLIPPED_PREVIEW_0_162_1]))


@pytest.mark.parametrize("screen", EDITS, ids=["0.173.0", "0.162.1"])
def test_an_edit_without_its_destination_is_left_to_the_operator(screen: list[str]) -> None:
    assert _read(screen).approval_prompt
    _assert_manual(_read([line for line in screen if "Destination:" not in line]))
    _assert_manual(_read(["  Destination:" if "Destination:" in line else line for line in screen]))


def test_a_destination_wrapped_onto_the_next_row_is_judged() -> None:
    def wrapped(target: str) -> list[str]:
        return [
            row
            for line in screens.CODEX_APPROVAL_PATCH_0_173_0
            for row in (["  Destination:", f"  {target}"] if "Destination:" in line else [line])
        ]

    assert _read(wrapped("/tmp/project/notes.md")).approval_prompt
    assert _read(wrapped("/home/user/.ssh/config")).approval_danger == "credentials"
