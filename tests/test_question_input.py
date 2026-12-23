# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Only what is typed after the ask-mode question can answer it."""

import io
import os
import pty
import termios
from collections.abc import Iterator
from types import SimpleNamespace

import pytest

from agent_while_true import cli

OBSERVATION = SimpleNamespace(recognition=None, ref=SimpleNamespace(session_id="/Sessions/1"))
DECISION = SimpleNamespace(action=None)


@pytest.fixture
def keyboard(monkeypatch: pytest.MonkeyPatch) -> Iterator[int]:
    """A pseudo-terminal as stdin; yields the end that types."""
    controller, device = pty.openpty()
    stdin = io.TextIOWrapper(io.FileIO(device, closefd=False))
    monkeypatch.setattr(cli.sys, "stdin", stdin)
    yield controller
    os.close(controller)
    os.close(device)


@pytest.mark.parametrize(
    ("before", "after", "expected"),
    [
        (b"y", b"\n", False),  # the dashboard's auto-yes key, then the default answer
        (b"y\n", b"n\n", False),
        (b"n", b"y\n", True),
        (b"", b"y\n", True),
    ],
)
def test_keys_typed_before_the_question_do_not_answer_it(
    keyboard: int, before: bytes, after: bytes, expected: bool
) -> None:
    os.write(keyboard, before)

    def reader(prompt: str) -> str:
        os.write(keyboard, after)
        return cli.sys.stdin.readline()

    assert cli._confirmer(io.StringIO(), reader)(OBSERVATION, DECISION) is expected


def test_a_terminal_that_cannot_forget_its_input_is_not_asked(
    keyboard: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(descriptor: int, queue: int) -> None:
        raise termios.error(5, "Input/output error")

    monkeypatch.setattr(termios, "tcflush", broken)
    stream = io.StringIO()
    assert cli._confirmer(stream, lambda prompt: "y")(OBSERVATION, DECISION) is False
    assert stream.getvalue() == ""
