# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Giving up input control is final: nothing re-arms, and no reminder survives it.

Two ways exist to stop a watcher from typing: Shift+A and a handover to another
watcher. Neither may be undone by something the watcher remembered earlier.
"""

import io
import signal
import threading
import time
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

import pytest

from agent_while_true import cli
from agent_while_true.config import Config, Mode
from agent_while_true.control import ControlServer, request_view, request_yield_input
from agent_while_true.lock import SingleInstanceLock
from tests import harness
from tests.conftest import REAL_VIEW_WAIT


class Terminal(io.StringIO):
    def __init__(self, interactive: bool) -> None:
        super().__init__()
        self.interactive = interactive

    def isatty(self) -> bool:
        return self.interactive


def run_service(
    kit: harness.Harness,
    monkeypatch: pytest.MonkeyPatch,
    client: Callable[[Path], None],
) -> int:
    """Run the headless loop, holding the lock, until ``client`` is done with it."""
    config = kit.supervisor.config
    signals: dict[int, Callable[[int, None], None]] = {}
    monkeypatch.setattr(cli.signal, "signal", lambda signum, cb: signals.update({signum: cb}))
    monkeypatch.setattr(cli.HealthMonitor, "start", Mock())
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: False)
    worker = threading.Thread(target=client, args=(config.resolved_runtime_dir(),))

    def wait(self: ControlServer, timeout: float) -> bool:
        if worker.ident is None:
            worker.start()
        ready = REAL_VIEW_WAIT(self, min(timeout, 0.05))
        if not worker.is_alive():
            signals[signal.SIGTERM](signal.SIGTERM, None)
        return ready

    monkeypatch.setattr(ControlServer, "wait", wait)
    lock = SingleInstanceLock.in_directory(config.resolved_runtime_dir())
    lock.acquire()
    args = cli.build_parser().parse_args(["run", "--auto", "--all"])
    try:
        return cli._loop(kit.supervisor, config, args, Terminal(False), lock)
    finally:
        lock.release()
        worker.join(5)


def test_shift_a_stops_a_watcher_that_had_deferred_its_arming(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    kit = harness.build(tmp_path, mode=Mode.AUTO)
    wanted = kit.supervisor.config
    observing = replace(wanted, mode=Mode.OBSERVE)
    kit.supervisor.config = observing
    lock = SingleInstanceLock.in_directory(wanted.resolved_runtime_dir())
    incumbent = SingleInstanceLock.in_directory(wanted.resolved_runtime_dir())
    incumbent.acquire()
    seen: list[tuple[Mode, bool]] = []
    keys = iter(["A", "A", "", "", "q"])

    def read(self: cli.TerminalKeys, timeout: float) -> str:
        incumbent.release()
        seen.append((kit.supervisor.config.mode, lock.held))
        return next(keys)

    monkeypatch.setattr(cli.signal, "signal", lambda signum, callback: None)
    monkeypatch.setattr(cli.HealthMonitor, "start", Mock())
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(cli.TerminalKeys, "read", read)
    args = cli.build_parser().parse_args(["run", "--auto"])
    try:
        code = cli._loop(kit.supervisor, observing, args, Terminal(True), lock, deferred=wanted)
    finally:
        incumbent.release()
        lock.release()

    assert code == cli.EXIT_OK
    off = (Mode.OBSERVE, False)
    assert seen == [off, (Mode.AUTO, True), off, off, off]


def test_shift_a_from_an_attached_dashboard_stops_a_service_that_had_yielded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    kit = harness.build(tmp_path, config=Config(mode=Mode.AUTO, scan_interval=30))
    after_switching_off: list[object] = []

    def press_a_until(runtime: Path, mode: str) -> None:
        """A key that arrives during a scan is applied after the reply to it."""
        shown = request_view(runtime, {"keys": ["A"]})["mode"]
        deadline = time.monotonic() + 5
        while shown != mode:
            assert time.monotonic() < deadline
            shown = request_view(runtime, {"keys": []})["mode"]

    def client(runtime: Path) -> None:
        assert request_yield_input(runtime)[0]
        press_a_until(runtime, "auto")
        press_a_until(runtime, "observe")
        kit.clock.advance(cli.HANDOVER_GRACE_SECONDS + 1)
        for _ in range(3):
            after_switching_off.append(request_view(runtime, {"keys": []})["mode"])

    assert run_service(kit, monkeypatch, client) == cli.EXIT_INTERRUPTED
    assert after_switching_off == ["observe"] * 3


def test_a_refused_takeover_keeps_waiting_for_the_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Shift+A that did not get input control changes nothing, including the wait."""
    kit = harness.build(tmp_path, mode=Mode.AUTO)
    wanted = kit.supervisor.config
    observing = replace(wanted, mode=Mode.OBSERVE)
    kit.supervisor.config = observing
    lock = SingleInstanceLock.in_directory(wanted.resolved_runtime_dir())
    incumbent = SingleInstanceLock.in_directory(wanted.resolved_runtime_dir())
    incumbent.acquire()
    keys = iter(["A", "free", "", "q"])

    def read(self: cli.TerminalKeys, timeout: float) -> str:
        key = next(keys)
        if key == "free":
            incumbent.release()
            return ""
        return key

    monkeypatch.setattr(cli.signal, "signal", lambda signum, callback: None)
    monkeypatch.setattr(cli.HealthMonitor, "start", Mock())
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(cli.TerminalKeys, "read", read)
    monkeypatch.setattr(cli, "request_yield_input", lambda runtime: (False, "action-in-flight"))
    args = cli.build_parser().parse_args(["run", "--auto"])
    try:
        cli._loop(kit.supervisor, observing, args, Terminal(True), lock, deferred=wanted)
        assert lock.held
    finally:
        incumbent.release()
        lock.release()
    assert kit.supervisor.config.mode is Mode.AUTO


def test_yielding_input_control_drops_a_waiting_whip_reminder(tmp_path: Path) -> None:
    kit = harness.build(tmp_path, mode=Mode.AUTO)
    config = kit.supervisor.config
    lock = SingleInstanceLock.in_directory(config.resolved_runtime_dir())
    lock.acquire()
    kit.supervisor.whip_queue["tab"] = Mock()

    assert cli._InputControl(kit.supervisor, lock, config)._yield_input()["ok"]

    assert kit.supervisor.whip_queue == {}


def test_switching_to_observe_drops_a_waiting_whip_reminder(tmp_path: Path) -> None:
    """A paused dashboard scans nothing, so the scan cannot be what drops it."""
    kit = harness.build(tmp_path, mode=Mode.AUTO)
    config = kit.supervisor.config
    lock = SingleInstanceLock.in_directory(config.resolved_runtime_dir())
    lock.acquire()
    kit.supervisor.whip_queue["tab"] = Mock()

    observing, _ = cli._toggle_runtime_mode(kit.supervisor, config, lock)

    assert observing.mode is Mode.OBSERVE
    assert kit.supervisor.whip_queue == {}
