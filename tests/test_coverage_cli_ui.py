# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Edge paths of the command-line loop and the dashboard renderer.

Each case drives the real code against the deterministic fakes of
``tests.harness``: no Konsole, D-Bus, network, service or real runtime
directory is touched, and every assertion that input could be typed is matched
by the gate that allows it.
"""

import io
import os
import random
import signal
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import Mock

import pytest

from agent_while_true import cli, whip
from agent_while_true.config import Config, Mode
from agent_while_true.control import ControlServer, request_view
from agent_while_true.fsm import Supervisor, whip_keystrokes
from agent_while_true.lock import SingleInstanceLock
from agent_while_true.quota import Availability, QuotaSnapshot, QuotaWindow
from agent_while_true.terminal.fake import FakeAdapter
from agent_while_true.ui import (
    _usage_role,
    _wrap,
    format_reset_in,
    quota_meter,
    render_viewport,
)
from tests import harness as harness_module
from tests import screens

TAB = "/Sessions/1"
NOW = datetime(2026, 9, 5, 20, 0, tzinfo=UTC)


class Interactive(io.StringIO):
    def isatty(self) -> bool:
        return True


class Headless(io.StringIO):
    def isatty(self) -> bool:
        return False


def _log(tmp_path: Path) -> str:
    return (tmp_path / "agent-while-true.log").read_text(encoding="utf-8")


def _claude_kit(tmp_path: Path, screen: list[str], *, config: Config):
    kit = harness_module.build(tmp_path, config=config)
    info = kit.inspector.add_claude(4101)
    ref = kit.terminal.add(TAB, shell_pid=100, foreground_pid=4101, screen=list(screen))
    kit.supervisor.select(ref, info.identity, "claude", "api : claude")
    return kit


def _interactive_loop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kit, read, *, hold_lock: bool
) -> tuple[int, str, bool]:
    """Run the interactive dashboard loop with scripted keys until it quits."""
    monkeypatch.setattr(cli.signal, "signal", lambda signum, handler: None)
    monkeypatch.setattr(
        cli.shutil, "get_terminal_size", lambda fallback=None: os.terminal_size((120, 40))
    )
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(cli.TerminalKeys, "read", read)
    monkeypatch.setattr(cli.HealthMonitor, "start", lambda self: None)
    stream = Interactive()
    mode = kit.supervisor.config.mode
    flag = {Mode.AUTO: "--auto", Mode.ASK: "--ask", Mode.OBSERVE: "--observe"}[mode]
    args = cli.build_parser().parse_args(["run", flag, "--no-color"])
    lock = SingleInstanceLock.in_directory(tmp_path / "runtime")
    if hold_lock:
        lock.acquire()
    try:
        code = cli._loop(kit.supervisor, kit.supervisor.config, args, stream, lock)
        held = lock.held
    finally:
        lock.release()
    return code, stream.getvalue(), held


def _scripted(keys: list[str]):
    pressed = iter(keys)
    return lambda self, timeout: next(pressed, "q")


def _headless_service(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, waits: int = 2):
    """Prepare the headless full-auto service loop; it stops after ``waits`` idle waits."""
    kit = harness_module.build(tmp_path, config=Config(mode=Mode.AUTO, scan_interval=30))
    signals: dict[int, object] = {}
    monkeypatch.setattr(cli.signal, "signal", lambda signum, cb: signals.update({signum: cb}))
    monkeypatch.setattr(cli.HealthMonitor, "start", Mock())
    monkeypatch.setattr(cli.HealthMonitor, "stop", Mock())
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: False)
    calls = [0]

    def wait(self: ControlServer, timeout: float) -> bool:
        calls[0] += 1
        if calls[0] >= waits:
            signals[signal.SIGTERM](signal.SIGTERM, None)  # type: ignore[operator]
        return False

    monkeypatch.setattr(ControlServer, "wait", wait)

    def run() -> int:
        config = kit.supervisor.config
        lock = SingleInstanceLock.in_directory(config.resolved_runtime_dir())
        lock.acquire()
        args = cli.build_parser().parse_args(["run", "--auto", "--all"])
        try:
            return cli._loop(kit.supervisor, config, args, Headless(), lock)
        finally:
            lock.release()

    return kit, run


# -- command_run -------------------------------------------------------------


def test_an_interactive_run_without_a_service_starts_its_own_watcher(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    (tmp_path / "run").mkdir()
    inspector = harness_module.FakeInspector()
    info = inspector.add_claude(15102)
    terminal = FakeAdapter()
    terminal.add(
        TAB,
        shell_pid=100,
        foreground_pid=info.identity.pid,
        screen=list(screens.CLAUDE_IDLE_COMPOSER),
        title="project : claude",
    )
    monkeypatch.setattr(cli, "KonsoleAdapter", lambda: terminal)
    monkeypatch.setattr(cli, "SystemInspector", lambda: inspector)
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True)
    attach = Mock(return_value=None)
    monkeypatch.setattr(cli, "_attach", attach)
    looped: list[tuple[Supervisor, Config]] = []

    def fake_loop(supervisor, config, args, stream, lock, deferred=None) -> int:
        looped.append((supervisor, config))
        return cli.EXIT_OK

    monkeypatch.setattr(cli, "_loop", fake_loop)

    code = cli.main(["run", "--observe", "--all"], stream=Interactive())

    assert code == cli.EXIT_OK
    # It looked for a background watcher first, found none, then watched itself.
    attach.assert_called_once()
    [(supervisor, config)] = looped
    assert config.mode is Mode.OBSERVE
    assert [session.identity for session in supervisor.sessions.values()] == [info.identity]
    assert terminal.sent == []


# -- whip --------------------------------------------------------------------


def test_a_whip_reports_a_tab_it_refused_as_skipped(tmp_path: Path) -> None:
    kit = _claude_kit(tmp_path, screens.CLAUDE_IDLE_COMPOSER, config=Config(mode=Mode.AUTO))
    # A different process now runs in the watched tab: it must never be typed into.
    replacement = kit.inspector.add_claude(4999, start_time=777)
    kit.terminal.sessions[TAB].foreground_pid = replacement.identity.pid
    lock = SingleInstanceLock.in_directory(tmp_path / "runtime")
    lock.acquire()
    counter = whip.WhipCounter(rng=random.Random(3))
    try:
        note = cli._crack_whip(
            kit.supervisor, lock, counter, io.StringIO(), sleep=lambda _: None, animate=False
        )
    finally:
        lock.release()

    assert note == "whip cracked: reached 0/1; skipped 1x process-identity-changed"
    assert kit.sent == []
    assert kit.supervisor.whip_queue == {}
    assert counter.delivered == 0


def test_the_dashboard_delivers_a_queued_reminder_once_the_draft_is_gone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    kit = _claude_kit(tmp_path, screens.CLAUDE_DRAFT, config=Config(mode=Mode.AUTO))
    monkeypatch.setattr(cli, "_animate_whip", Mock())
    # Every pass scans, so the queue is offered after each key.
    monkeypatch.setattr(cli, "_scan_delay", lambda supervisor, interval: 0.0)
    pressed = iter(["", "w", "", "clear", "", "q"])
    sent_while_drafting: list[int] = []

    def read(self, timeout: float) -> str:
        key = next(pressed, "q")
        if key == "clear":
            sent_while_drafting.append(len(kit.sent))
            assert kit.supervisor.whip_queue, "the draft must have kept the reminder waiting"
            kit.terminal.set_screen(TAB, list(screens.CLAUDE_IDLE_COMPOSER))
            return ""
        return key

    code, output, _ = _interactive_loop(tmp_path, monkeypatch, kit, read, hold_lock=True)

    assert code == cli.EXIT_OK
    # Nothing was typed into the draft; the reminder landed once, after it was gone.
    assert sent_while_drafting == [0]
    assert len(kit.sent) == 1
    session, keys = kit.sent[0]
    assert session == TAB
    assert keys in {whip_keystrokes(whip.message(p)) for p in range(len(whip.PHRASES))}
    assert kit.supervisor.whip_queue == {}
    assert "whip reached 1 more tab once free" in output
    assert "reason=delivered-after-wait" in _log(tmp_path)


# -- mode and auto-yes switches -----------------------------------------------


def test_auto_yes_in_ask_mode_says_it_confirms_and_answers_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    kit = _claude_kit(
        tmp_path,
        screens.CLAUDE_APPROVAL_YES_NO,
        config=Config(mode=Mode.ASK, auto_yes_at_start=False),
    )

    code, output, _ = _interactive_loop(
        tmp_path, monkeypatch, kit, _scripted(["y", "", "q"]), hold_lock=True
    )

    assert code == cli.EXIT_OK
    assert "auto-yes on, but ask mode confirms each action (Shift+A for full auto)" in output
    # Permission prompts are answered only in full auto.
    assert kit.sent == []


def test_leaving_full_auto_returns_to_ask_mode_and_keeps_input_control(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    kit = _claude_kit(
        tmp_path,
        screens.CLAUDE_IDLE_COMPOSER,
        config=Config(mode=Mode.ASK, auto_yes_at_start=False),
    )

    code, output, held = _interactive_loop(
        tmp_path, monkeypatch, kit, _scripted(["A", "", "A", "", "q"]), hold_lock=True
    )

    assert code == cli.EXIT_OK
    assert "full auto enabled" in output
    assert "full auto disabled; ask mode confirms every action" in output
    assert kit.supervisor.config.mode is Mode.ASK
    # Codex composer continuation was a full-auto opt-in only.
    assert kit.supervisor.config.policy.allow_codex_auto_resume is False
    # Ask mode still types once a human confirms, so it keeps the lock.
    assert held is True
    log = _log(tmp_path)
    assert "event=mode_changed previous=ask new=full-auto" in log
    assert "event=mode_changed previous=full-auto new=ask" in log
    assert kit.sent == []


# -- attached viewer ---------------------------------------------------------


def test_ctrl_c_closes_an_attached_view_and_restores_the_cursor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: list[list[str]] = []

    def fake_view(runtime: Path, payload: dict[str, object]) -> dict[str, object]:
        sent.append(list(payload["keys"]))  # type: ignore[call-overload]
        return {"ok": True, "frame": "FRAME", "pid": 7, "version": "9.9"}

    def interrupted(self, timeout: float) -> str:
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "view_available", lambda runtime_dir: True)
    monkeypatch.setattr(cli, "request_view", fake_view)
    monkeypatch.setattr(cli.TerminalKeys, "read", interrupted)
    stream = Interactive()

    code = cli._attach(Config(runtime_dir=tmp_path), cli.build_parser().parse_args(["run"]), stream)

    assert code == cli.EXIT_OK
    assert sent == [[]]
    assert "FRAME" in stream.getvalue()
    assert stream.getvalue().endswith(cli.SHOW_CURSOR)


# -- headless service --------------------------------------------------------


def test_keys_beyond_the_mid_scan_bound_are_dropped_not_applied_later(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    kit, run = _headless_service(tmp_path, monkeypatch, waits=2)
    replies: list[dict[str, object]] = []
    original_tick = Supervisor.tick

    def slow_tick(self: Supervisor) -> list:
        if not replies:
            runtime = self.config.resolved_runtime_dir()

            def client() -> None:
                # A full batch fills the held keys; one more key has no room.
                full = ["y"] * cli.VIEW_MAX_KEYS
                replies.append(request_view(runtime, {"keys": full, "width": 168, "height": 40}))
                replies.append(request_view(runtime, {"keys": ["y"], "width": 168, "height": 40}))

            worker = threading.Thread(target=client)
            worker.start()
            while worker.is_alive():
                self.between_steps()
                worker.join(0.01)
        return original_tick(self)

    monkeypatch.setattr(Supervisor, "tick", slow_tick)

    assert run() == cli.EXIT_INTERRUPTED

    assert len(replies) == 2
    toggles = [line for line in _log(tmp_path).splitlines() if "event=auto_yes_toggled" in line]
    # The start default, then exactly the bounded batch of held keys.
    assert len(toggles) == 1 + cli.VIEW_MAX_KEYS
    assert "source=start" in toggles[0]
    # An even number of y presses left auto-yes where full auto started it.
    assert "enabled=true" in toggles[-1]
    assert kit.sent == []


def test_a_failing_view_between_scan_steps_never_aborts_the_scan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    kit, run = _headless_service(tmp_path, monkeypatch, waits=1)
    failing = {"now": False}
    real_poll = ControlServer.poll
    finished: list[bool] = []
    original_tick = Supervisor.tick

    def poll(self: ControlServer, handler) -> int:
        if failing["now"]:
            raise RuntimeError("presentation broke")
        return real_poll(self, handler)

    def tick(self: Supervisor) -> list:
        failing["now"] = True
        try:
            self.between_steps()
        finally:
            failing["now"] = False
        decisions = original_tick(self)
        finished.append(True)
        return decisions

    monkeypatch.setattr(ControlServer, "poll", poll)
    monkeypatch.setattr(Supervisor, "tick", tick)

    assert run() == cli.EXIT_INTERRUPTED

    assert finished == [True]
    assert "event=view_failed reason=RuntimeError" in _log(tmp_path)
    assert kit.sent == []


# -- --all discovery ---------------------------------------------------------


def test_all_mode_never_selects_a_tab_without_an_agent(tmp_path: Path) -> None:
    kit = harness_module.build(tmp_path, mode=Mode.OBSERVE)
    shell = kit.inspector.add_shell(700)
    kit.terminal.add("/Sessions/3", shell_pid=700, foreground_pid=shell.identity.pid)
    claude = kit.inspector.add_claude(4101, tty="pts/4")
    kit.terminal.add(TAB, shell_pid=100, foreground_pid=4101)

    cli._sync_all_sessions(kit.supervisor)

    assert [session.identity for session in kit.supervisor.sessions.values()] == [claude.identity]
    assert [session.ref.session_id for session in kit.supervisor.sessions.values()] == [TAB]


# -- renderer ----------------------------------------------------------------


def test_wrapping_into_no_room_or_nothing_yields_one_empty_line() -> None:
    assert _wrap("anything", 0) == [""]
    assert _wrap("anything", -3) == [""]
    assert _wrap("", 10) == [""]
    assert _wrap("äöü wide 漢字", 4) == ["äöü ", "wide", " 漢", "字"]


def test_a_missing_reset_counts_down_as_a_dash() -> None:
    assert format_reset_in(None, NOW) == "-"
    assert format_reset_in(NOW - timedelta(minutes=1), NOW) == "due"


def _snapshot(*windows: QuotaWindow) -> QuotaSnapshot:
    return QuotaSnapshot(
        provider="claude",
        availability=Availability.AVAILABLE,
        source="test",
        observed_at=NOW,
        windows=windows,
    )


@pytest.mark.parametrize(
    ("used", "role"), [(0.0, "healthy"), (74.9, "healthy"), (75.0, "warning"), (100.0, "danger")]
)
def test_usage_colour_follows_the_used_share(used: float, role: str) -> None:
    snapshot = _snapshot(QuotaWindow("session", used, NOW + timedelta(hours=1)))
    assert _usage_role(snapshot, "session") == role
    assert _usage_role(snapshot, "weekly") == "dim"


def test_a_window_the_provider_did_not_report_has_no_meter() -> None:
    snapshot = _snapshot(QuotaWindow("session", 40.0, NOW + timedelta(hours=1)))
    assert quota_meter(snapshot, "weekly") == "-"
    assert quota_meter(snapshot, "session") == "[██░░░]  40%"


def test_a_viewport_without_rows_or_lines_is_empty() -> None:
    assert render_viewport("one\ntwo", 0, 0) == ""
    assert render_viewport("one\ntwo", -1, 0) == ""
    assert render_viewport("", 5, 0) == ""
    assert render_viewport("one\ntwo", None, 0) == "one\ntwo"
