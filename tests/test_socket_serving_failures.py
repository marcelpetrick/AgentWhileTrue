# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A socket that cannot be served costs only itself, and says so once.

It is retried for as long as the watcher runs, and a server that is merely slow
to answer is never mistaken for a dead one.
"""

import signal
import socket
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import Mock

import pytest

from agent_while_true import cli, control
from agent_while_true.config import Config, Mode
from agent_while_true.control import (
    VIEW_SOCKET_FILENAME,
    ControlError,
    ControlServer,
    view_available,
)
from agent_while_true.lock import SingleInstanceLock
from tests import harness
from tests.test_input_ownership import Terminal


@pytest.fixture
def server(tmp_path: Path) -> Iterator[ControlServer]:
    served = ControlServer.in_directory(tmp_path, VIEW_SOCKET_FILENAME)
    served.start()
    yield served
    served.close()


def _log(tmp_path: Path) -> str:
    return (tmp_path / "agent-while-true.log").read_text(encoding="utf-8")


def test_a_live_server_with_a_full_backlog_keeps_its_socket(
    tmp_path: Path, server: ControlServer
) -> None:
    before = server.path.stat().st_ino
    for _ in range(5):
        with socket.socket(socket.AF_UNIX) as client:
            client.settimeout(5)
            client.connect(str(server.path))
    with pytest.raises(ControlError, match="another instance owns"):
        ControlServer.in_directory(tmp_path, VIEW_SOCKET_FILENAME).start()
    assert server.path.stat().st_ino == before
    assert view_available(tmp_path)


@pytest.mark.parametrize(
    ("error", "listening"),
    [
        (ConnectionRefusedError(), False),
        (FileNotFoundError(), False),
        (BlockingIOError(), True),
        (TimeoutError(), True),
        (PermissionError(), True),
    ],
)
def test_only_a_refusal_or_a_missing_file_proves_that_nobody_listens(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error: OSError, listening: bool
) -> None:
    probe = Mock()
    probe.__enter__ = Mock(return_value=probe)
    probe.__exit__ = Mock(return_value=None)
    probe.connect.side_effect = error
    monkeypatch.setattr(control.socket, "socket", Mock(return_value=probe))
    assert view_available(tmp_path) is listening


def test_a_runtime_directory_that_cannot_be_made_costs_only_the_view(tmp_path: Path) -> None:
    kit = harness.build(tmp_path)
    blocked = tmp_path / "blocked"
    blocked.mkdir(mode=0o500)
    view = ControlServer.in_directory(blocked / "run", VIEW_SOCKET_FILENAME)
    cli._start_view(view, kit.supervisor)
    assert not view.active
    assert _log(tmp_path).count("event=view_unavailable") == 1


def test_a_stale_socket_that_cannot_be_removed_is_a_control_error(tmp_path: Path) -> None:
    runtime = tmp_path / "run"
    runtime.mkdir()
    server = ControlServer.in_directory(runtime)
    server.path.touch()
    runtime.chmod(0o500)
    try:
        with pytest.raises(ControlError, match="cannot serve"):
            server.start()
    finally:
        runtime.chmod(0o700)


def test_a_socket_that_cannot_be_created_is_a_control_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(control.socket, "socket", Mock(side_effect=OSError("too many open files")))
    with pytest.raises(ControlError, match="cannot serve"):
        ControlServer.in_directory(tmp_path).start()


def test_a_standing_control_failure_is_logged_once_per_outage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Longer than the 107 bytes that a socket address can hold.
    config = Config(mode=Mode.AUTO, state_dir=tmp_path, runtime_dir=tmp_path / ("r" * 100))
    kit = harness.build(tmp_path, config=config)
    lock = SingleInstanceLock.in_directory(config.resolved_runtime_dir())
    lock.acquire()
    side = cli._InputControl(kit.supervisor, lock, config)
    try:
        for _ in range(10):
            side.tick(config)
        assert _log(tmp_path).count("event=control_unavailable") == 1

        # A served socket ends the outage, so the next one is news again.
        with monkeypatch.context() as working:
            working.setattr(ControlServer, "start", lambda self: None)
            side.tick(config)
        side.tick(config)
        assert _log(tmp_path).count("event=control_unavailable") == 2
    finally:
        side.close()
        lock.release()


def test_a_service_serves_its_view_once_the_first_one_has_left(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    kit = harness.build(tmp_path, config=Config(mode=Mode.OBSERVE, scan_interval=5))
    config = kit.supervisor.config
    runtime = config.resolved_runtime_dir()
    first = ControlServer.in_directory(runtime, VIEW_SOCKET_FILENAME)
    first.start()
    signals: dict[int, object] = {}
    monkeypatch.setattr(cli.signal, "signal", lambda signum, cb: signals.update({signum: cb}))
    monkeypatch.setattr(cli.time, "monotonic", kit.clock.mono)
    waits = 0
    served: list[bool] = []

    def wait(self: ControlServer, timeout: float) -> bool:
        nonlocal waits
        waits += 1
        kit.clock.advance(timeout)
        if waits == 4:
            assert not self.active
            first.close()
        elif waits == 6:
            served.append(self.active and view_available(runtime))
            signals[signal.SIGTERM](signal.SIGTERM, None)  # type: ignore[operator]
        return False

    monkeypatch.setattr(ControlServer, "wait", wait)
    args = cli.build_parser().parse_args(["run", "--observe", "--all"])
    lock = SingleInstanceLock.in_directory(runtime)
    assert cli._loop(kit.supervisor, config, args, Terminal(False), lock) == cli.EXIT_INTERRUPTED
    assert served == [True]
    assert _log(tmp_path).count("event=view_unavailable") == 1
