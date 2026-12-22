# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Several bytes waiting on the keyboard: typed keys count, sequences and pastes do not.

An arrow key is ``ESC [ A`` and ``A`` alone switches full auto, so no part of
an escape sequence or of pasted text may ever be delivered as a key.
"""

import io
import os
import pty
import threading
from collections.abc import Iterator

import pytest

from agent_while_true import tui
from agent_while_true.tui import TerminalKeys


@pytest.fixture
def keyboard(monkeypatch: pytest.MonkeyPatch) -> Iterator[int]:
    controller, terminal = pty.openpty()
    monkeypatch.setattr(tui.sys, "stdin", io.TextIOWrapper(io.FileIO(terminal, closefd=False)))
    yield controller
    os.close(controller)
    os.close(terminal)


def _read(keys: TerminalKeys, count: int) -> list[str]:
    return [keys.read(0.05) for _ in range(count)]


@pytest.mark.parametrize(
    "burst",
    [
        b"\x1b[A" * 3,  # Up, whose tail is the full-auto key
        b"\x1bOP" * 3,  # F1, whose tail is the hibernate key
        b"\x1b",
        b"j\x1b[A",
        b"\x1b[Aj",
    ],
)
def test_a_burst_with_an_escape_sequence_is_discarded_whole(keyboard: int, burst: bytes) -> None:
    os.write(keyboard, burst)
    assert _read(TerminalKeys(True), 5) == [""] * 5


def test_queued_keys_arrive_one_per_call_and_in_order(keyboard: int) -> None:
    os.write(keyboard, b"jjkG")
    assert _read(TerminalKeys(True), 5) == ["j", "j", "k", "G", ""]


def test_pasted_text_is_dropped_whole(keyboard: int) -> None:
    os.write(keyboard, b"Please Apply the whip, yes, quickly: Always")
    assert _read(TerminalKeys(True), 6) == [""] * 6


def test_keys_work_again_after_a_discarded_burst(keyboard: int) -> None:
    keys = TerminalKeys(True)
    os.write(keyboard, b"\x1b[A" * 3)
    assert keys.read(0.05) == ""
    os.write(keyboard, b"t")
    assert keys.read(1) == "t"


def test_an_escape_sequence_split_in_transit_is_still_one_burst(
    keyboard: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tui, "KEY_SETTLE_SECONDS", 1.0, raising=False)
    os.write(keyboard, b"\x1b")
    rest = threading.Timer(0.1, os.write, (keyboard, b"[A"))
    rest.start()
    assert _read(TerminalKeys(True), 1) == [""]
    rest.join()
    monkeypatch.setattr(tui, "KEY_SETTLE_SECONDS", 0.05, raising=False)
    assert _read(TerminalKeys(True), 2) == ["", ""]


def _chunks(monkeypatch: pytest.MonkeyPatch, chunks: list[bytes]) -> None:
    """Deliver ``chunks`` one per read, with input waiting until they run out."""
    monkeypatch.setattr(tui.sys.stdin, "fileno", lambda: 7)
    monkeypatch.setattr(tui.termios, "tcgetattr", lambda fd: ["m"])
    monkeypatch.setattr(tui.termios, "tcsetattr", lambda *args: None)
    monkeypatch.setattr(tui.tty, "setcbreak", lambda *args: None)
    monkeypatch.setattr(tui.select, "select", lambda *args: ([7] if chunks else [], [], []))
    monkeypatch.setattr(tui.os, "read", lambda fd, size: chunks.pop(0))


def test_the_tail_of_a_long_paste_is_not_typed(monkeypatch: pytest.MonkeyPatch) -> None:
    _chunks(monkeypatch, [b"some pasted words " * 10, b"and more", b"Ap"])
    assert _read(TerminalKeys(True), 3) == [""] * 3


@pytest.mark.parametrize(
    "pieces", [[b"A", b" sentence that somebody pasted"], [b"A word", b" and", b" more words"]]
)
def test_a_paste_that_starts_with_a_few_bytes_is_not_typed(
    monkeypatch: pytest.MonkeyPatch, pieces: list[bytes]
) -> None:
    _chunks(monkeypatch, pieces)
    assert _read(TerminalKeys(True), 2) == ["", ""]


def test_a_closed_terminal_ends_the_burst(monkeypatch: pytest.MonkeyPatch) -> None:
    _chunks(monkeypatch, [b"\x1b", b"", b"A"])
    assert TerminalKeys(True).read(0.05) == ""


def test_endless_input_cannot_hold_the_dashboard(monkeypatch: pytest.MonkeyPatch) -> None:
    chunks = [b"flood"] * 1000
    _chunks(monkeypatch, chunks)
    assert TerminalKeys(True).read(0.05) == ""
    assert chunks
