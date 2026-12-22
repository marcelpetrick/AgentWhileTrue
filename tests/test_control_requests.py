# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Serving requests: promptly, within a bound, and only for someone still there."""

import io
import json
import os
import pty
import signal
import socket
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from unittest.mock import Mock

import pytest

from agent_while_true import cli
from agent_while_true.config import Config, Mode
from agent_while_true.control import (
    OP_YIELD_INPUT,
    SOCKET_FILENAME,
    ControlServer,
    request_view,
    request_yield_input,
)
from agent_while_true.lock import SingleInstanceLock
from tests import harness
from tests.conftest import REAL_VIEW_WAIT
from tests.test_input_ownership import Terminal, run_service


@pytest.fixture
def server(tmp_path: Path) -> Iterator[ControlServer]:
    served = ControlServer.in_directory(tmp_path)
    served.start()
    yield served
    served.close()


def _connect(path: Path, payload: bytes) -> socket.socket:
    client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    client.settimeout(5)
    client.connect(str(path))
    client.sendall(payload)
    return client


def test_a_requester_that_gave_up_does_not_cost_input_control(tmp_path: Path) -> None:
    kit = harness.build(tmp_path, mode=Mode.AUTO)
    config = kit.supervisor.config
    lock = SingleInstanceLock.in_directory(config.resolved_runtime_dir())
    lock.acquire()
    side = cli._InputControl(kit.supervisor, lock, config)
    side.tick(config)
    try:
        _connect(side.server.path, b'{"op":"yield-input"}\n').close()
        after, note = side.tick(config)

        assert after.mode is Mode.AUTO
        assert lock.held
        assert note == ""
    finally:
        side.close()
        lock.release()


def test_a_waiting_requester_is_served_and_an_abandoned_one_is_told_why(
    server: ControlServer,
) -> None:
    calls: list[str] = []

    def handler(op: str, request: dict[str, object]) -> dict[str, object]:
        calls.append(op)
        return {"ok": True}

    line = json.dumps({"op": OP_YIELD_INPUT}).encode() + b"\n"
    with _connect(server.path, line) as waiting:
        assert server.poll(handler) == 1
        assert json.loads(waiting.recv(1024)) == {"ok": True}
    with _connect(server.path, line) as half_closed:
        half_closed.shutdown(socket.SHUT_WR)
        time.sleep(0.05)
        assert server.poll(handler) == 0
        assert json.loads(half_closed.recv(1024)) == {"ok": False, "reason": "requester-gone"}
    assert calls == [OP_YIELD_INPUT]


def test_a_trickling_client_cannot_hold_the_loop(server: ControlServer) -> None:
    client = _connect(server.path, b"x")
    done = threading.Event()

    def trickle() -> None:
        for _ in range(100):
            if done.wait(0.1):
                return
            try:
                client.sendall(b"x")
            except OSError:
                return

    sender = threading.Thread(target=trickle)
    sender.start()
    started = time.monotonic()
    try:
        assert server.poll(lambda op, request: {"ok": True}) == 0
        assert time.monotonic() - started < 5
    finally:
        done.set()
        sender.join()
        client.close()


def test_a_request_that_misses_the_deadline_between_reads_is_dropped(
    server: ControlServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The bound holds even when every single read is quick."""
    clock = iter(range(100))
    monkeypatch.setattr(time, "monotonic", lambda: float(next(clock)))
    with _connect(server.path, b'{"op":"status"}\n'):
        assert server.poll(lambda op, request: {"ok": True}) == 0


def _run_until(
    kit: harness.Harness, monkeypatch: pytest.MonkeyPatch, stream: io.StringIO
) -> tuple[int, dict[int, Callable[[int, None], None]]]:
    config = kit.supervisor.config
    lock = SingleInstanceLock.in_directory(config.resolved_runtime_dir())
    lock.acquire()
    args = cli.build_parser().parse_args(["run", "--auto"])
    try:
        return cli._loop(kit.supervisor, config, args, stream, lock)
    finally:
        lock.release()


def test_a_dashboard_waiting_for_a_key_still_hands_input_over_promptly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    kit = harness.build(tmp_path, config=Config(mode=Mode.AUTO, scan_interval=60))
    runtime = kit.supervisor.config.resolved_runtime_dir()
    controller, terminal = pty.openpty()
    monkeypatch.setattr(cli.signal, "signal", lambda signum, callback: None)
    monkeypatch.setattr(cli.HealthMonitor, "start", Mock())
    stdin = io.TextIOWrapper(io.FileIO(terminal, closefd=False))
    monkeypatch.setattr(cli.sys, "stdin", stdin)
    outcome: list[bool] = []

    def client() -> None:
        deadline = time.monotonic() + 10
        while not (runtime / SOCKET_FILENAME).exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        time.sleep(0.3)  # the dashboard is in its key wait by now
        outcome.append(request_yield_input(runtime, timeout=15)[0])
        os.write(controller, b"q")

    caller = threading.Thread(target=client)
    caller.start()
    try:
        assert _run_until(kit, monkeypatch, Terminal(True)) == cli.EXIT_OK
    finally:
        caller.join(20)
        os.close(controller)
        os.close(terminal)
    assert outcome == [True]


def test_an_idle_service_hands_input_over_promptly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    kit = harness.build(tmp_path, config=Config(mode=Mode.AUTO, scan_interval=30))
    runtime = kit.supervisor.config.resolved_runtime_dir()
    signals: dict[int, Callable[[int, None], None]] = {}
    monkeypatch.setattr(cli.signal, "signal", lambda signum, cb: signals.update({signum: cb}))
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: False)
    monkeypatch.setattr(ControlServer, "wait", REAL_VIEW_WAIT)
    outcome: list[bool] = []

    def client() -> None:
        deadline = time.monotonic() + 10
        while not (runtime / SOCKET_FILENAME).exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        time.sleep(0.3)
        outcome.append(request_yield_input(runtime, timeout=15)[0])
        signals[signal.SIGTERM](signal.SIGTERM, None)

    caller = threading.Thread(target=client)
    caller.start()
    assert _run_until(kit, monkeypatch, Terminal(False)) == cli.EXIT_INTERRUPTED
    caller.join(20)
    assert outcome == [True]


def test_a_paused_service_sleeps_between_requests(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    kit = harness.build(tmp_path, config=Config(mode=Mode.AUTO, scan_interval=2))
    timeouts: list[float] = []

    def client(runtime: Path) -> None:
        request_view(runtime, {"keys": ["s"]})
        served = ControlServer.wait

        def record(self: ControlServer, timeout: float) -> bool:
            timeouts.append(timeout)
            return served(self, timeout)

        monkeypatch.setattr(ControlServer, "wait", record)
        time.sleep(0.3)

    run_service(kit, monkeypatch, client)

    assert timeouts
    assert all(timeout > 0 for timeout in timeouts), timeouts[:5]
