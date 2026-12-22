# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The background service and a standalone dashboard rotate one log together."""

import fcntl
import logging
import os
import shutil
import threading
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from agent_while_true.logging_setup import OwnerOnlyRotatingFileHandler

Open = Callable[..., OwnerOnlyRotatingFileHandler]


@pytest.fixture
def path(tmp_path: Path) -> Path:
    directory = tmp_path / "state"
    directory.mkdir()
    return directory / "agent-while-true.log"


@pytest.fixture
def watcher(path: Path) -> Iterator[Open]:
    opened: list[OwnerOnlyRotatingFileHandler] = []

    def start(max_bytes: int = 300, backups: int = 5) -> OwnerOnlyRotatingFileHandler:
        handler = OwnerOnlyRotatingFileHandler(
            path, maxBytes=max_bytes, backupCount=backups, encoding="utf-8"
        )
        opened.append(handler)
        return handler

    yield start
    for handler in opened:
        handler.close()


def _write(handler: logging.Handler, text: str) -> None:
    handler.handle(logging.LogRecord("t", logging.INFO, "", 0, text, None, None))


def _backup(path: Path, number: int = 1) -> Path:
    return path.with_name(f"{path.name}.{number}")


def test_a_rotation_by_one_watcher_is_followed_by_the_other(path: Path, watcher: Open) -> None:
    first, second = watcher(), watcher()
    for number in range(4):
        _write(second, f"second {number} " + "x" * 50)
    while not _backup(path).exists():
        _write(first, "first " + "x" * 50)
    _write(second, "after the rotation")

    assert path.read_text().endswith("after the rotation\n")
    # One full file was rotated once; its nearly empty successor was not.
    assert not _backup(path, 2).exists()
    for handler in (first, second):
        assert os.fstat(handler.stream.fileno()).st_ino == path.stat().st_ino


def test_the_shared_size_decides_not_what_one_watcher_wrote(path: Path, watcher: Open) -> None:
    first, second = watcher(), watcher()
    for number in range(20):
        _write((first, second)[number % 2], "x" * 50)
    sizes = [entry.stat().st_size for entry in path.parent.iterdir()]
    assert len(sizes) > 2
    assert max(sizes) <= 300


def test_two_busy_watchers_lose_no_record(path: Path, watcher: Open) -> None:
    def fill(handler: logging.Handler, name: str) -> None:
        for number in range(200):
            _write(handler, f"{name}-{number}")

    threads = [
        threading.Thread(target=fill, args=(watcher(1000, 100), name)) for name in ("a", "b")
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    written = [line for entry in path.parent.iterdir() for line in entry.read_text().splitlines()]
    assert sorted(written) == sorted(f"{name}-{n}" for name in ("a", "b") for n in range(200))


def test_a_stuck_watcher_delays_rotation_never_the_record(path: Path, watcher: Open) -> None:
    """A stopped process may hold the lock for good; supervision must go on."""
    handler = watcher()
    held = os.open(path.parent, os.O_RDONLY)
    try:
        fcntl.flock(held, fcntl.LOCK_EX)
        for _ in range(8):
            _write(handler, "y" * 60)
        assert path.read_text().count("\n") == 8
        assert not _backup(path).exists()
    finally:
        os.close(held)
    _write(handler, "rotated now")
    assert path.read_text() == "rotated now\n"
    assert _backup(path).exists()


def test_a_removed_log_directory_never_raises(path: Path, watcher: Open, capsys) -> None:
    handler = watcher()
    _write(handler, "before")
    shutil.rmtree(path.parent)
    _write(handler, "after")
    assert not path.parent.exists()
    assert capsys.readouterr().err == ""


def test_a_deleted_log_is_started_again(path: Path, watcher: Open) -> None:
    handler = watcher()
    _write(handler, "before")
    path.unlink()
    _write(handler, "after")
    assert path.read_text() == "after\n"
    assert path.stat().st_mode & 0o777 == 0o600


def test_a_log_without_a_size_limit_never_rotates(path: Path, watcher: Open) -> None:
    handler = watcher(0)
    for _ in range(20):
        _write(handler, "z" * 100)
    assert [entry.name for entry in path.parent.iterdir()] == [path.name]


def test_a_closed_handler_opens_the_log_again_for_a_late_record(path: Path, watcher: Open) -> None:
    handler = watcher()
    handler.stream.close()
    handler.stream = None
    _write(handler, "late")
    assert path.read_text() == "late\n"


def test_a_record_larger_than_the_limit_does_not_rotate_an_empty_log(
    path: Path, watcher: Open
) -> None:
    _write(watcher(), "w" * 1000)
    assert [entry.name for entry in path.parent.iterdir()] == [path.name]
