# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""What an attached dashboard asks for during a scan is done right after it."""

import signal
import threading
from collections.abc import Callable
from pathlib import Path
from unittest.mock import Mock

import pytest

from agent_while_true import cli
from agent_while_true.config import Config, Mode
from agent_while_true.control import ControlServer, request_view
from agent_while_true.fsm import Supervisor
from agent_while_true.lock import SingleInstanceLock
from tests import harness
from tests.test_input_ownership import Terminal


def _ask_mid_scan(supervisor: Supervisor, keys: list[str]) -> None:
    """Send one request and serve it from the scan's own steps."""
    runtime = supervisor.config.resolved_runtime_dir()
    client = threading.Thread(target=request_view, args=(runtime, {"keys": keys}))
    client.start()
    while client.is_alive():
        supervisor.between_steps()
        client.join(0.01)


def _run(
    kit: harness.Harness,
    monkeypatch: pytest.MonkeyPatch,
    after_wait: Callable[[int], float],
    *,
    waits: int,
) -> list[float]:
    """Run the headless loop for ``waits`` idle waits; return their timeouts."""
    config = kit.supervisor.config
    signals: dict[int, object] = {}
    timeouts: list[float] = []
    monkeypatch.setattr(cli.signal, "signal", lambda signum, cb: signals.update({signum: cb}))
    monkeypatch.setattr(cli.time, "monotonic", kit.clock.mono)
    monkeypatch.setattr(cli.HealthMonitor, "start", Mock())

    def wait(self: ControlServer, timeout: float) -> bool:
        timeouts.append(timeout)
        kit.clock.advance(max(timeout, after_wait(len(timeouts))))
        if len(timeouts) == waits:
            signals[signal.SIGTERM](signal.SIGTERM, None)  # type: ignore[operator]
        return False

    monkeypatch.setattr(ControlServer, "wait", wait)
    lock = SingleInstanceLock.in_directory(config.resolved_runtime_dir())
    args = cli.build_parser().parse_args(["run", "--observe", "--all"])
    assert cli._loop(kit.supervisor, config, args, Terminal(False), lock) == cli.EXIT_INTERRUPTED
    return timeouts


def test_a_key_held_during_a_scan_is_applied_without_an_idle_wait(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    kit = harness.build(tmp_path, config=Config(mode=Mode.OBSERVE, scan_interval=60))
    original = Supervisor.tick
    asked: list[bool] = []

    def tick(self: Supervisor) -> list:
        if not asked:
            asked.append(True)
            _ask_mid_scan(self, ["p"])
        return original(self)

    monkeypatch.setattr(Supervisor, "tick", tick)
    timeouts = _run(kit, monkeypatch, lambda number: 0.0, waits=2)
    assert timeouts[0] == 0
    # Applied by then: the loop slept once, for no time at all.
    assert "event=hibernate_requested" in (tmp_path / "agent-while-true.log").read_text()


def test_accounts_asked_for_during_a_rediscovery_appear_with_the_next_scan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    kit = harness.build(tmp_path, config=Config(mode=Mode.OBSERVE, scan_interval=5))
    info = kit.inspector.add_claude(4101)
    kit.terminal.add("/Sessions/1", shell_pid=100, foreground_pid=info.identity.pid)
    monkeypatch.setattr(cli, "_display_identity", lambda provider, pid, account: f"{account}")
    original = cli._sync_all_sessions
    shown: list[bool] = []

    def sync(supervisor: Supervisor, *, show_accounts: bool = False) -> None:
        if not shown:
            _ask_mid_scan(supervisor, [])
        shown.append(show_accounts)
        original(supervisor, show_accounts=show_accounts)

    monkeypatch.setattr(cli, "_sync_all_sessions", sync)
    # Only the first wait lasts long enough for a scheduled rediscovery.
    long_first = {1: cli.REDISCOVERY_INTERVAL_SECONDS + 1}
    _run(kit, monkeypatch, lambda number: long_first.get(number, 0.0), waits=3)
    assert shown == [False, True]
    assert [session.account_label for session in kit.supervisor.sessions.values()] == ["True"]
