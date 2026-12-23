# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A stop request ends every wait at once, and never turns into an answer.

The signals here are real ones, sent to this process while the code under test
blocks. Handlers that were installed before a test are put back afterwards.
"""

import io
import os
import pty
import signal
import termios
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import Mock

import pytest

from agent_while_true import cli
from agent_while_true.config import Config, Mode
from agent_while_true.control import ControlServer
from agent_while_true.fsm import Supervisor
from agent_while_true.lock import SingleInstanceLock
from tests import harness, screens
from tests.conftest import REAL_VIEW_WAIT
from tests.pty_dashboard import Dashboard
from tests.test_input_ownership import Terminal

STOPS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)


@pytest.fixture(autouse=True)
def _handlers_are_put_back() -> Iterator[None]:
    before = {signum: signal.getsignal(signum) for signum in STOPS}
    yield
    for signum, handler in before.items():
        signal.signal(signum, handler)


@pytest.fixture
def terminal(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[int, int]]:
    """A pseudo-terminal as stdin; yields its controlling and terminal ends."""
    controller, device = pty.openpty()
    monkeypatch.setattr(cli.sys, "stdin", io.TextIOWrapper(io.FileIO(device, closefd=False)))
    yield controller, device
    os.close(controller)
    os.close(device)


def _later(seconds: float, action, *args) -> threading.Timer:
    timer = threading.Timer(seconds, action, args)
    timer.daemon = True
    timer.start()
    return timer


def _stop_soon(signum: int) -> threading.Thread:
    """Send ``signum`` to this process once the code under test handles it.

    Any earlier it would meet the handler of the test run itself.
    """
    earlier = signal.getsignal(signum)

    def send() -> None:
        deadline = time.monotonic() + 20
        while signal.getsignal(signum) == earlier:
            if time.monotonic() > deadline:
                return
            time.sleep(0.01)
        time.sleep(0.3)  # into the wait that the signal has to end
        os.kill(os.getpid(), signum)

    thread = threading.Thread(target=send, daemon=True)
    thread.start()
    return thread


def _ask_kit(tmp_path: Path, reader, stream: io.StringIO, *, tabs: int = 1) -> harness.Harness:
    kit = harness.build(tmp_path, mode=Mode.ASK)
    for number in range(1, tabs + 1):
        info = kit.inspector.add_claude(4100 + number, tty=f"pts/{number}")
        ref = kit.terminal.add(
            f"/Sessions/{number}",
            shell_pid=100 + number,
            foreground_pid=info.identity.pid,
            screen=list(screens.CLAUDE_LIMIT_MENU_SHORTLY),
        )
        kit.supervisor.select(ref, info.identity, "claude", "api : claude")
    kit.supervisor.confirm = cli._confirmer(stream, reader)
    return kit


def _loop(kit: harness.Harness, stream: io.StringIO, *flags: str) -> int:
    config = kit.supervisor.config
    lock = SingleInstanceLock.in_directory(config.resolved_runtime_dir())
    if config.mode.may_send_input:
        lock.acquire()
    args = cli.build_parser().parse_args(["run", *flags])
    try:
        return cli._loop(kit.supervisor, config, args, stream, lock)
    finally:
        lock.release()


def test_the_prompt_sends_when_the_operator_agrees(tmp_path: Path) -> None:
    """The control for the cases below: without a stop, this y does type."""
    stream = io.StringIO()
    kit = _ask_kit(tmp_path, lambda prompt: "y", stream)
    assert _loop(kit, stream, "--ask", "--once") == cli.EXIT_OK
    assert len(kit.sent) == 1


@pytest.mark.parametrize("signum", STOPS)
def test_a_stop_at_the_prompt_declines_it_before_any_answer(tmp_path: Path, signum: int) -> None:
    answers, answer = os.pipe()

    def reader(prompt: str) -> str:
        return os.read(answers, 1).decode()

    stream = io.StringIO()
    kit = _ask_kit(tmp_path, reader, stream, tabs=2)
    stop = _stop_soon(signum)
    late = _later(12, os.write, answer, b"yy")  # one for each tab
    started = time.monotonic()
    try:
        code = _loop(kit, stream, "--ask", "--once")
    finally:
        elapsed = time.monotonic() - started
        stop.join()
        late.cancel()
        late.join()
        os.close(answers)
        os.close(answer)
    assert kit.sent == []
    assert code == cli.EXIT_INTERRUPTED
    assert elapsed < 10
    # The other tab is not asked about by a watcher that is already stopping.
    assert stream.getvalue().count("[y/N]") == 1


def test_a_stop_just_after_the_answer_still_declines(tmp_path: Path) -> None:
    stream = io.StringIO()
    kit = _ask_kit(tmp_path, lambda prompt: "n", stream)

    def confirm(observation, decision) -> bool:
        try:
            signal.raise_signal(signal.SIGTERM)
        except Exception:
            return True
        return True

    kit.supervisor.confirm = confirm
    assert _loop(kit, stream, "--ask", "--once") == cli.EXIT_INTERRUPTED
    assert kit.sent == []


def test_a_stop_ends_the_wait_for_a_key(tmp_path: Path, monkeypatch, terminal) -> None:
    controller, device = terminal
    monkeypatch.setattr(cli.HealthMonitor, "start", Mock())
    kit = harness.build(tmp_path, config=Config(mode=Mode.OBSERVE, scan_interval=60))
    before = termios.tcgetattr(device)
    stop = _stop_soon(signal.SIGTERM)
    fallback = _later(20, os.write, controller, b"q")
    try:
        code = _loop(kit, Terminal(True), "--observe")
    finally:
        stop.join()
        fallback.cancel()
        fallback.join()
    assert code == cli.EXIT_INTERRUPTED
    assert termios.tcgetattr(device) == before


def test_a_stop_ends_the_idle_wait_of_a_service(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(ControlServer, "wait", REAL_VIEW_WAIT)
    kit = harness.build(tmp_path, config=Config(mode=Mode.OBSERVE, scan_interval=30))
    stop = _stop_soon(signal.SIGTERM)
    started = time.monotonic()
    assert _loop(kit, Terminal(False), "--observe", "--all") == cli.EXIT_INTERRUPTED
    stop.join()
    assert time.monotonic() - started < 20


def test_repeated_and_late_stop_signals_are_harmless(tmp_path: Path, monkeypatch) -> None:
    """An impatient second Ctrl+C must not interrupt the cleanup of the first."""
    handlers = {}
    monkeypatch.setattr(cli.signal, "signal", lambda signum, cb: handlers.update({signum: cb}))

    def wait(self: ControlServer, timeout: float) -> bool:
        handlers[signal.SIGINT](signal.SIGINT, None)
        handlers[signal.SIGINT](signal.SIGINT, None)
        return True

    monkeypatch.setattr(ControlServer, "wait", wait)
    kit = harness.build(tmp_path, mode=Mode.OBSERVE)
    assert _loop(kit, Terminal(False), "--observe", "--all") == cli.EXIT_INTERRUPTED
    handlers[signal.SIGTERM](signal.SIGTERM, None)

    # The same when the first signal arrives only after the loop has ended.
    monkeypatch.setattr(cli, "render_line", lambda *args: "")
    assert _loop(kit, Terminal(False), "--observe", "--once") == cli.EXIT_OK
    handlers[signal.SIGTERM](signal.SIGTERM, None)


def _auto_kit(tmp_path: Path) -> harness.Harness:
    """One tab whose permission box auto-yes answers once a scan has seen it."""
    kit = harness.build(tmp_path, mode=Mode.AUTO)
    info = kit.inspector.add_claude(4101)
    ref = kit.terminal.add(
        "/Sessions/1",
        shell_pid=101,
        foreground_pid=info.identity.pid,
        screen=list(screens.CLAUDE_APPROVAL_YES_NO),
    )
    kit.supervisor.select(ref, info.identity, "claude", "api : claude")
    return kit


@pytest.mark.parametrize("stopped", [False, True])
def test_a_stop_during_the_scan_leaves_what_follows_it_undone(
    tmp_path: Path, monkeypatch, stopped: bool
) -> None:
    kit = _auto_kit(tmp_path)
    scan = Supervisor.tick
    reminders = Mock(return_value={})

    def tick(self: Supervisor) -> list:
        decisions = scan(self)
        self.whip_queue["waiting"] = Mock()
        if stopped:
            signal.raise_signal(signal.SIGTERM)
        return decisions

    monkeypatch.setattr(Supervisor, "tick", tick)
    monkeypatch.setattr(Supervisor, "deliver_queued_whips", reminders)
    code = _loop(kit, io.StringIO(), "--auto", "--once")
    assert code == (cli.EXIT_INTERRUPTED if stopped else cli.EXIT_OK)
    assert len(kit.sent) == (0 if stopped else 1)
    assert reminders.call_count == (0 if stopped else 1)


def test_a_stop_during_the_rediscovery_starts_no_scan(tmp_path: Path, monkeypatch) -> None:
    kit = _auto_kit(tmp_path)
    scan = Mock(return_value=[])
    monkeypatch.setattr(cli, "REDISCOVERY_INTERVAL_SECONDS", 0.0)
    monkeypatch.setattr(
        Supervisor, "prune_and_rebind", lambda self: signal.raise_signal(signal.SIGTERM)
    )
    monkeypatch.setattr(Supervisor, "tick", scan)
    assert _loop(kit, io.StringIO(), "--auto", "--once") == cli.EXIT_INTERRUPTED
    scan.assert_not_called()


def _attach(tmp_path: Path, stream: io.StringIO) -> int | None:
    return cli._attach(Config(runtime_dir=tmp_path), cli.build_parser().parse_args(["run"]), stream)


@pytest.mark.parametrize("signum", [signal.SIGTERM, signal.SIGHUP])
def test_a_terminated_view_restores_the_terminal(
    tmp_path: Path, monkeypatch, terminal, signum: int
) -> None:
    controller, device = terminal
    reply = {"ok": True, "frame": "FRAME", "pid": 7, "version": "9.9"}
    monkeypatch.setattr(cli, "view_available", lambda runtime: True)
    monkeypatch.setattr(cli, "request_view", lambda runtime, payload: reply)
    earlier = Mock()  # stands in for the default action, which would end the test run
    signal.signal(signum, earlier)
    before = termios.tcgetattr(device)
    stop = _stop_soon(signum)
    fallback = _later(20, os.write, controller, b"q")
    stream = Terminal(True)
    try:
        code = _attach(tmp_path, stream)
    finally:
        stop.join()
        fallback.cancel()
        fallback.join()
    assert code == cli.EXIT_INTERRUPTED
    assert stream.getvalue().endswith(cli.SHOW_CURSOR)
    assert termios.tcgetattr(device) == before
    earlier.assert_not_called()
    # A caller that goes on to start its own watcher finds its handlers again.
    assert signal.getsignal(signum) is earlier


def test_a_terminated_view_does_not_wait_for_a_silent_service(tmp_path: Path, monkeypatch) -> None:
    def silent(runtime: Path, payload: dict[str, object]) -> dict[str, object]:
        os.kill(os.getpid(), signal.SIGTERM)
        time.sleep(20)
        return {"ok": True, "frame": "FRAME", "pid": 7, "version": "9.9"}

    monkeypatch.setattr(cli, "view_available", lambda runtime: True)
    monkeypatch.setattr(cli, "request_view", silent)
    monkeypatch.setattr(cli.TerminalKeys, "read", lambda self, timeout: "q")
    signal.signal(signal.SIGTERM, Mock())
    stream = Terminal(True)
    started = time.monotonic()
    assert _attach(tmp_path, stream) == cli.EXIT_INTERRUPTED
    assert time.monotonic() - started < 10
    assert stream.getvalue().endswith(cli.SHOW_CURSOR)


@pytest.mark.e2e
def test_a_real_prompt_ends_on_a_stop_without_typing(tmp_path: Path) -> None:
    dashboard = Dashboard(tmp_path, driver=Path(__file__).with_name("pty_ask_prompt.py"))
    dashboard.read_until(lambda text: "[y/N]" in text, timeout=30)
    os.kill(dashboard.pid, signal.SIGTERM)
    dashboard.read_until(lambda text: "typed=" in text, timeout=30)
    assert "typed=0" in dashboard.text
    assert dashboard.text.count("[y/N]") == 1
    _, status = os.waitpid(dashboard.pid, 0)
    assert os.waitstatus_to_exitcode(status) == cli.EXIT_INTERRUPTED
