# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A log stream that breaks costs at most its own records, never the watcher."""

import errno
import io
import logging
from collections.abc import Iterator
from pathlib import Path

import pytest

from agent_while_true.logging_setup import OwnerOnlyRotatingFileHandler


@pytest.fixture
def path(tmp_path: Path) -> Path:
    return tmp_path / "agent-while-true.log"


@pytest.fixture
def handler(path: Path) -> Iterator[OwnerOnlyRotatingFileHandler]:
    opened = OwnerOnlyRotatingFileHandler(path, maxBytes=300, backupCount=2, encoding="utf-8")
    yield opened
    opened.close()


def _write(handler: logging.Handler, text: str) -> None:
    handler.handle(logging.LogRecord("t", logging.INFO, "", 0, text, None, None))


class _FullDisk:
    """An open log whose last flush fails, as it does on a full disk."""

    def __init__(self, real: io.TextIOWrapper) -> None:
        self.real = real

    def fileno(self) -> int:
        return self.real.fileno()

    def close(self) -> None:
        self.real.close()
        raise OSError(errno.ENOSPC, "no space left on device")


def test_a_failed_last_flush_does_not_cost_the_following_records(
    path: Path, handler: OwnerOnlyRotatingFileHandler
) -> None:
    _write(handler, "before")
    handler.stream = _FullDisk(handler.stream)  # type: ignore[assignment]
    path.unlink()
    _write(handler, "first")
    _write(handler, "second")
    assert path.read_text() == "first\nsecond\n"


def test_a_closed_stream_is_replaced_instead_of_raising(
    path: Path, handler: OwnerOnlyRotatingFileHandler
) -> None:
    _write(handler, "before")
    handler.stream.close()
    _write(handler, "after")
    assert path.read_text() == "before\nafter\n"
