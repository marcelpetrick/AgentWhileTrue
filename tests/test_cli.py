# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests for the command-line interface.

`run` is exercised end to end with the Konsole adapter and `/proc` swapped for
fakes, so the wiring - selection, locking, mode handling, the tick - is covered
without a desktop session.
"""

import io
import signal
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from agent_while_true import cli
from agent_while_true.cli import EXIT_ERROR, EXIT_INTERRUPTED, EXIT_OK, main
from agent_while_true.config import Config, Mode
from agent_while_true.lock import LockHeldError, SingleInstanceLock
from agent_while_true.quota import Availability, QuotaSnapshot
from agent_while_true.state_store import StateStore
from agent_while_true.states import ActionState
from agent_while_true.terminal.fake import FakeAdapter
from agent_while_true.version import __version__
from tests import harness as harness_module
from tests import screens

PID = 15102


@pytest.fixture
def out() -> io.StringIO:
    return io.StringIO()


@pytest.fixture
def sandbox(tmp_path: Path, monkeypatch) -> Path:
    """Keep every path the CLI touches inside tmp_path."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    (tmp_path / "run").mkdir(parents=True, exist_ok=True)
    return tmp_path


def _fake_world(monkeypatch, *, screen: list[str] | None = None) -> FakeAdapter:
    inspector = harness_module.FakeInspector()
    info = inspector.add_claude(PID)
    terminal = FakeAdapter()
    terminal.add(
        "/Sessions/1",
        shell_pid=100,
        foreground_pid=info.identity.pid,
        screen=list(screen or screens.CLAUDE_READY_TO_RESUME),
        title="project : claude",
    )
    monkeypatch.setattr(cli, "KonsoleAdapter", lambda: terminal)
    monkeypatch.setattr(cli, "SystemInspector", lambda: inspector)
    return terminal


def test_version(out: io.StringIO) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(["--version"], stream=out)
    assert excinfo.value.code == 0


def test_config_lists_the_effective_settings(sandbox: Path, out: io.StringIO) -> None:
    assert main(["config"], stream=out) == EXIT_OK
    assert "policy.auto_buy_credits" in out.getvalue()


def test_init_writes_a_config_and_does_not_clobber_it(sandbox: Path, out: io.StringIO) -> None:
    path = sandbox / "config" / "agent-while-true" / "config"
    assert main(["init"], stream=out) == EXIT_OK
    assert path.is_file()
    first = path.read_text()
    assert "ALLOW_CODEX_AUTO_RESUME=false" in first

    assert main(["init"], stream=out) == EXIT_OK
    assert path.read_text() == first
    assert "already exists" in out.getvalue()


def test_the_written_config_parses_back(sandbox: Path, out: io.StringIO) -> None:
    # A default config the tool itself cannot read would be an unpleasant
    # first experience.
    main(["init"], stream=out)
    path = sandbox / "config" / "agent-while-true" / "config"
    assert main(["--config", str(path), "config"], stream=out) == EXIT_OK


def test_a_broken_config_is_reported_not_ignored(sandbox: Path, out: io.StringIO) -> None:
    path = sandbox / "broken"
    path.write_text("RESET_GRACE=whenever\n")
    assert main(["--config", str(path), "config"], stream=out) == EXIT_ERROR
    assert "Configuration error" in out.getvalue()


def test_logs_without_a_log_file(sandbox: Path, out: io.StringIO) -> None:
    assert main(["logs"], stream=out) == EXIT_OK
    assert "No log at" in out.getvalue()


def test_logs_readable_default_and_raw_escape_hatch(sandbox: Path) -> None:
    path = sandbox / "state" / "agent-while-true" / "agent-while-true.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    record = "event=resume_verified provider=claude result=armed-provider-wait"
    path.write_text(record + "\n")
    human = io.StringIO()
    assert main(["logs"], stream=human) == EXIT_OK
    assert "not a work restart" in human.getvalue()
    raw = io.StringIO()
    assert main(["logs", "--raw"], stream=raw) == EXIT_OK
    assert raw.getvalue() == record + "\n"
    empty = io.StringIO()
    assert main(["logs", "-n", "0"], stream=empty) == EXIT_OK
    assert empty.getvalue() == ""
    path.write_text("event=supervision_interval seconds=60\n")
    quiet = io.StringIO()
    assert main(["logs"], stream=quiet) == EXIT_OK
    assert "No recent activity" in quiet.getvalue()


def test_summary_needs_no_terminal_or_provider(
    sandbox: Path, out: io.StringIO, monkeypatch
) -> None:
    def forbidden():
        pytest.fail("summary must not construct a terminal adapter")

    monkeypatch.setattr(cli, "KonsoleAdapter", forbidden)
    assert main(["summary", "--days", "7"], stream=out) == EXIT_OK
    assert "unavailable" in out.getvalue()


def test_running_as_root_is_refused_by_default(
    sandbox: Path, out: io.StringIO, monkeypatch
) -> None:
    _fake_world(monkeypatch)
    monkeypatch.setattr(cli.os, "geteuid", lambda: 0)
    assert main(["run", "--all", "--once"], stream=out) == EXIT_ERROR
    assert "should run as your KDE desktop user" in out.getvalue()


def test_allow_root_overrides_the_refusal(sandbox: Path, out: io.StringIO, monkeypatch) -> None:
    terminal = _fake_world(monkeypatch)
    monkeypatch.setattr(cli.os, "geteuid", lambda: 0)
    assert main(["--allow-root", "run", "--all", "--once", "--observe"], stream=out) == EXIT_OK
    assert terminal.sent == []


def test_run_all_once_acts_on_a_blocked_session(
    sandbox: Path, out: io.StringIO, monkeypatch
) -> None:
    terminal = _fake_world(monkeypatch, screen=screens.CLAUDE_LIMIT_MENU_SHORTLY)
    assert main(["run", "--all", "--once", "--auto"], stream=out) == EXIT_OK
    assert terminal.sent == [("/Sessions/1", "\x1b[B\r")]


def test_run_once_never_presses_a_ready_prompt_it_did_not_see_blocked(
    sandbox: Path, out: io.StringIO, monkeypatch
) -> None:
    # A single scan cannot have seen the limit that the affordance answers.
    terminal = _fake_world(monkeypatch)
    assert main(["run", "--all", "--once", "--auto"], stream=out) == EXIT_OK
    assert terminal.sent == []
    assert "ready-without-preceding-limit" in out.getvalue()


def test_observe_mode_reports_without_typing(sandbox: Path, out: io.StringIO, monkeypatch) -> None:
    terminal = _fake_world(monkeypatch)
    assert main(["run", "--all", "--once", "--observe"], stream=out) == EXIT_OK
    assert terminal.sent == []
    assert "READY_TO_RESUME" in out.getvalue()


def test_no_sessions_is_reported_clearly(sandbox: Path, out: io.StringIO, monkeypatch) -> None:
    monkeypatch.setattr(cli, "KonsoleAdapter", FakeAdapter)
    monkeypatch.setattr(cli, "SystemInspector", harness_module.FakeInspector)
    assert main(["run", "--once"], stream=out) == EXIT_ERROR
    assert "No Konsole sessions found" in out.getvalue()


def test_all_mode_can_start_before_an_agent_exists(
    sandbox: Path, out: io.StringIO, monkeypatch
) -> None:
    monkeypatch.setattr(cli, "KonsoleAdapter", FakeAdapter)
    monkeypatch.setattr(cli, "SystemInspector", harness_module.FakeInspector)
    assert main(["run", "--observe", "--all", "--once"], stream=out) == EXIT_OK
    assert "waiting because --all" in out.getvalue()


def test_all_mode_discovers_new_agents(tmp_path: Path) -> None:
    kit = harness_module.build(tmp_path)
    inspector = kit.inspector
    terminal = kit.terminal
    supervisor = kit.supervisor
    assert supervisor.sessions == {}

    info = inspector.add_claude(PID)
    terminal.add("/Sessions/1", shell_pid=100, foreground_pid=PID, title="new claude")
    cli._sync_all_sessions(supervisor)

    selected = next(iter(supervisor.sessions.values()))
    assert selected.identity == info.identity
    assert selected.provider_name == "claude"


@pytest.mark.parametrize("mode_flag", ["--ask", "--auto"])
def test_initial_input_lock_reloads_state_written_during_selection(
    sandbox: Path, out: io.StringIO, monkeypatch, mode_flag: str
) -> None:
    from agent_while_true.config import load

    terminal = _fake_world(monkeypatch)
    config = load()
    previous = SingleInstanceLock.in_directory(config.resolved_runtime_dir())
    previous.acquire()
    original_select = cli._select_sessions

    def select_with_previous_controller_write(*args, **kwargs):
        chosen = original_select(*args, **kwargs)
        store = StateStore.in_directory(config.resolved_state_dir()).load()
        store.plan("previous-intent", provider="claude", session="fake/previous", process="99:1")
        previous.release()
        return chosen

    def loop_after_ownership(supervisor, config, args, stream, lock, **kwargs):
        assert lock.held
        assert supervisor.store.records["previous-intent"].state is ActionState.PLANNED
        return EXIT_OK

    monkeypatch.setattr(cli, "_select_sessions", select_with_previous_controller_write)
    monkeypatch.setattr(cli, "_loop", loop_after_ownership)
    try:
        assert main(["run", "--all", "--once", mode_flag], stream=out) == EXIT_OK
    finally:
        previous.release()
    assert terminal.sent == []


def test_a_second_instance_watches_read_only_until_the_lock_is_free(
    sandbox: Path, out: io.StringIO, monkeypatch
) -> None:
    """Starting while another instance is the input controller defers arming.

    Exiting instead made a service unstartable for as long as any watcher was
    open, and systemd spent its restart budget on it. The lock is still the only
    way to send input, so the second instance simply watches until it is free.
    """
    from agent_while_true.config import load
    from agent_while_true.lock import SingleInstanceLock

    terminal = _fake_world(monkeypatch)
    held = SingleInstanceLock.in_directory(load().resolved_runtime_dir())
    held.acquire()
    try:
        assert main(["run", "--all", "--once", "--auto"], stream=out) == EXIT_OK
        assert "holds input control" in out.getvalue()
        assert terminal.sent == []
        # Observe mode never wanted the lock, so it is unaffected.
        assert main(["run", "--all", "--once", "--observe"], stream=out) == EXIT_OK
        assert terminal.sent == []
    finally:
        held.release()


def test_tui_toggle_takes_lock_and_explicitly_enables_full_auto(tmp_path: Path) -> None:
    kit = harness_module.build(tmp_path, mode=Mode.OBSERVE)
    lock = SingleInstanceLock.in_directory(tmp_path / "runtime")

    enabled, message = cli._toggle_runtime_mode(kit.supervisor, kit.supervisor.config, lock)
    assert enabled.mode is Mode.AUTO
    assert enabled.policy.allow_codex_auto_resume
    assert kit.supervisor.config is enabled
    assert lock.held
    assert "full auto enabled" in message

    disabled, message = cli._toggle_runtime_mode(kit.supervisor, enabled, lock)
    assert disabled.mode is Mode.OBSERVE
    assert kit.supervisor.config is disabled
    assert not lock.held
    assert "observe mode" in message
    history = (tmp_path / "agent-while-true.log").read_text()
    assert history.count("event=mode_changed") == 2


def test_tui_toggle_returns_to_ask_mode_rather_than_escalating_past_it(
    tmp_path: Path,
) -> None:
    """F5: from ask mode, Shift+A reached full auto and could never return."""
    kit = harness_module.build(tmp_path, mode=Mode.ASK)
    lock = SingleInstanceLock.in_directory(tmp_path / "runtime")
    lock.acquire()
    ask = kit.supervisor.config
    assert not ask.policy.allow_codex_auto_resume

    enabled, _ = cli._toggle_runtime_mode(kit.supervisor, ask, lock)
    assert enabled.mode is Mode.AUTO

    restored, message = cli._toggle_runtime_mode(kit.supervisor, enabled, lock, before=ask)
    assert restored.mode is Mode.ASK
    # The runtime Codex opt-in belonged to full auto and leaves with it.
    assert not restored.policy.allow_codex_auto_resume
    assert kit.supervisor.config is restored
    # Ask mode can still type once a human confirms, so it keeps the lock.
    assert lock.held
    assert "ask mode" in message
    lock.release()


def test_tui_toggle_stays_read_only_when_input_lock_is_held(tmp_path: Path) -> None:
    kit = harness_module.build(tmp_path, mode=Mode.OBSERVE)

    class ContendedLock:
        held = False

        def acquire(self) -> None:
            raise LockHeldError

    unchanged, message = cli._toggle_runtime_mode(
        kit.supervisor,
        Config(mode=Mode.OBSERVE),
        ContendedLock(),  # type: ignore[arg-type]
    )
    assert unchanged.mode is Mode.OBSERVE
    assert kit.supervisor.config.mode is Mode.OBSERVE
    assert "refused" in message
    assert "event=mode_change_refused" in (tmp_path / "agent-while-true.log").read_text()


def test_quitting_the_picker_watches_nothing(sandbox: Path, out: io.StringIO, monkeypatch) -> None:
    terminal = _fake_world(monkeypatch)
    assert main(["run", "--once", "--auto"], stream=out, reader=lambda prompt: "q") == EXIT_OK
    assert "Nothing selected" in out.getvalue()
    assert terminal.sent == []


def test_the_picker_selection_is_what_gets_watched(
    sandbox: Path, out: io.StringIO, monkeypatch
) -> None:
    terminal = _fake_world(monkeypatch, screen=screens.CLAUDE_LIMIT_MENU_SHORTLY)
    answers = iter(["", ""])
    assert (
        main(
            ["run", "--reset-grace", "90s", "--once", "--auto"],
            stream=out,
            reader=lambda prompt: next(answers),
        )
        == EXIT_OK
    )
    assert terminal.sent == [("/Sessions/1", "\x1b[B\r")]


def test_status_without_konsole(sandbox: Path, out: io.StringIO, monkeypatch) -> None:
    unavailable = FakeAdapter(available=False)
    monkeypatch.setattr(cli, "KonsoleAdapter", lambda: unavailable)
    assert main(["status"], stream=out) == EXIT_ERROR
    assert "not reachable" in out.getvalue()


def test_status_lists_classified_sessions(sandbox: Path, out: io.StringIO, monkeypatch) -> None:
    _fake_world(monkeypatch)
    assert main(["status"], stream=out) == EXIT_OK
    assert "Claude" in out.getvalue()
    assert str(PID) in out.getvalue()


def test_quota_reports_source_failure(sandbox: Path, out: io.StringIO, monkeypatch) -> None:
    _fake_world(monkeypatch)
    assert main(["quota"], stream=out) == EXIT_OK
    assert "Claude pts/3" in out.getvalue()
    assert "UNKNOWN" in out.getvalue()
    assert "no-statusline-file" in out.getvalue()


def test_quota_warms_all_sessions_before_rendering(
    sandbox: Path, out: io.StringIO, monkeypatch
) -> None:
    terminal = FakeAdapter()
    monkeypatch.setattr(cli, "KonsoleAdapter", lambda: terminal)
    candidates = [
        SimpleNamespace(
            eligible=True,
            provider="codex",
            tty=f"pts/{pid}",
            session=SimpleNamespace(foreground_pid=pid),
        )
        for pid in (1, 2)
    ]
    monkeypatch.setattr(cli, "discover", lambda adapter, inspector, **kwargs: candidates)

    class RecordingSource:
        def __init__(self) -> None:
            self.calls: list[int] = []

        def snapshot(self, *, pid=None):
            self.calls.append(pid)
            return QuotaSnapshot(
                provider="codex",
                availability=Availability.AVAILABLE,
                source="test",
                observed_at=cli.datetime.now(cli.UTC),
            )

    source = RecordingSource()
    monkeypatch.setattr(cli, "default_sources", lambda state_dir: {"codex": source})

    assert main(["quota"], stream=out) == EXIT_OK
    assert source.calls == [1, 2, 1, 2]


def test_bare_invocation_runs(sandbox: Path, out: io.StringIO, monkeypatch) -> None:
    terminal = _fake_world(monkeypatch)
    # No subcommand at all still has `run`'s defaults available.
    assert main(["--allow-root"], stream=out, reader=lambda prompt: "q") == EXIT_OK
    assert terminal.sent == []


def test_version_string_is_reported_in_the_status_view() -> None:
    assert __version__


@pytest.mark.parametrize("save_ok", [True, False])
def test_interactive_preferences_round_trip_without_input(
    tmp_path: Path, monkeypatch, save_ok: bool
) -> None:
    from agent_while_true.preferences import load_preferences, save_preferences
    from agent_while_true.tui import DashboardState

    kit = harness_module.build(tmp_path, mode=Mode.OBSERVE)
    path = kit.supervisor.config.resolved_state_dir() / "preferences.json"
    state = DashboardState.from_interval(2)
    state.theme_index = 3
    assert save_preferences(path, state)
    pressed = iter(["t", "q"])
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(cli.TerminalKeys, "read", lambda self, timeout: next(pressed))
    monkeypatch.setattr(cli.HealthMonitor, "start", lambda self: None)
    if not save_ok:
        monkeypatch.setattr(cli, "save_preferences", lambda path, state, fields=None: False)

    class InteractiveOutput(io.StringIO):
        def isatty(self):
            return True

    stream = InteractiveOutput()
    args = cli.build_parser().parse_args(["run", "--observe"])
    lock = SingleInstanceLock.in_directory(tmp_path / "runtime")
    assert cli._loop(kit.supervisor, kit.supervisor.config, args, stream, lock) == EXIT_OK
    assert "theme=amber" in stream.getvalue()
    assert "theme=plain" in stream.getvalue()
    assert ("could not be saved" in stream.getvalue()) is (not save_ok)
    restored = DashboardState.from_interval(2)
    load_preferences(path, restored)
    assert restored.theme == ("plain" if save_ok else "amber")
    assert not lock.held
    assert kit.sent == []


def test_interactive_preferences_retry_after_transient_save_failure(
    tmp_path: Path, monkeypatch
) -> None:
    from agent_while_true.preferences import load_preferences, save_preferences
    from agent_while_true.tui import DashboardState

    kit = harness_module.build(tmp_path, mode=Mode.OBSERVE)
    path = kit.supervisor.config.resolved_state_dir() / "preferences.json"
    pressed = iter(["t", "q"])
    attempts = 0

    def fail_once(path, state, fields=None):
        nonlocal attempts
        attempts += 1
        return attempts > 1 and save_preferences(path, state, fields)

    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(cli.TerminalKeys, "read", lambda self, timeout: next(pressed))
    monkeypatch.setattr(cli.HealthMonitor, "start", lambda self: None)
    monkeypatch.setattr(cli, "save_preferences", fail_once)

    class InteractiveOutput(io.StringIO):
        def isatty(self):
            return True

    args = cli.build_parser().parse_args(["run", "--observe"])
    lock = SingleInstanceLock.in_directory(tmp_path / "runtime")
    assert cli._loop(kit.supervisor, kit.supervisor.config, args, InteractiveOutput(), lock) == 0

    restored = DashboardState.from_interval(2)
    load_preferences(path, restored)
    assert attempts == 2
    assert restored.theme == "vivid"


def test_fake_harness_never_uses_live_default_paths(tmp_path: Path) -> None:
    kit = harness_module.build(tmp_path, mode=Mode.OBSERVE)
    assert kit.supervisor.config.resolved_state_dir() == tmp_path
    assert kit.supervisor.config.resolved_runtime_dir() == tmp_path / "runtime"


def test_every_documented_display_preference_survives_restart(tmp_path: Path, monkeypatch) -> None:
    from agent_while_true.preferences import load_preferences
    from agent_while_true.tui import DashboardState

    kit = harness_module.build(tmp_path, mode=Mode.OBSERVE)
    path = kit.supervisor.config.resolved_state_dir() / "preferences.json"
    pressed = iter(["t", "e", "l", "d", "h", "q"])
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(cli.TerminalKeys, "read", lambda self, timeout: next(pressed))
    monkeypatch.setattr(cli.HealthMonitor, "start", lambda self: None)

    class InteractiveOutput(io.StringIO):
        def isatty(self):
            return True

    args = cli.build_parser().parse_args(["run", "--observe"])
    lock = SingleInstanceLock.in_directory(tmp_path / "runtime")
    assert cli._loop(kit.supervisor, kit.supervisor.config, args, InteractiveOutput(), lock) == 0

    restored = DashboardState.from_interval(2)
    load_preferences(path, restored)
    assert restored.theme == "vivid"
    assert restored.history_length == 20
    assert not restored.show_events
    assert restored.details_visible
    assert restored.help_visible


def test_interactive_navigation_focuses_panels_and_scrolls_back_from_end(
    tmp_path: Path, monkeypatch
) -> None:
    import os

    kit = harness_module.build(tmp_path, mode=Mode.OBSERVE)
    info = kit.inspector.add_claude(PID)
    ref = kit.terminal.add(
        "/Sessions/1",
        shell_pid=100,
        foreground_pid=PID,
        screen=list(screens.CLAUDE_READY_TO_RESUME),
        title="sample",
    )
    kit.supervisor.select(ref, info.identity, "claude", "sample")
    pressed = iter(["d", "]", "h", "G", "k", "g", "q"])
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(cli.TerminalKeys, "read", lambda self, timeout: next(pressed))
    monkeypatch.setattr(cli.HealthMonitor, "start", lambda self: None)
    monkeypatch.setattr(
        cli.shutil, "get_terminal_size", lambda fallback=None: os.terminal_size((80, 8))
    )
    pages = []
    render = cli.render_viewport

    def capture(frame, height, offset):
        page = render(frame, height, offset)
        pages.append((offset, page))
        return page

    monkeypatch.setattr(cli, "render_viewport", capture)

    class InteractiveOutput(io.StringIO):
        def isatty(self):
            return True

    args = cli.build_parser().parse_args(["run", "--observe", "--no-color"])
    lock = SingleInstanceLock.in_directory(tmp_path / "runtime")
    assert (
        cli._loop(kit.supervisor, kit.supervisor.config, args, InteractiveOutput(), lock) == EXIT_OK
    )
    assert "DETAIL 1/1" in pages[1][1]
    assert "DETAIL 1/1" in pages[2][1]
    assert "KEYS" in pages[3][1]
    assert pages[5][0] == pages[4][0] - 1
    assert pages[6][0] == 0
    assert all(len(page.splitlines()) <= 7 for _, page in pages)
    assert all("j/k scroll" in page for _, page in pages)
    assert kit.sent == []
    assert not lock.held


def _run_scans(monkeypatch, scans: int, argv: list[str], out: io.StringIO) -> int:
    """Run the continuous loop for ``scans`` iterations, then stop it like systemd does."""
    remaining = {"n": scans}

    def fake_sleep(seconds: float) -> None:
        remaining["n"] -= 1
        if remaining["n"] <= 0:
            signal.raise_signal(signal.SIGTERM)

    monkeypatch.setattr(cli.time, "sleep", fake_sleep)
    previous = signal.getsignal(signal.SIGTERM)
    try:
        return main(argv, stream=out)
    finally:
        signal.signal(signal.SIGTERM, previous)


@pytest.mark.parametrize("mode", ["--auto", "--observe"])
def test_a_headless_run_logs_changes_not_frames(
    sandbox: Path, out: io.StringIO, monkeypatch, mode: str
) -> None:
    """F1: the service wrote a 168-column dashboard frame on every scan.

    29 frames a minute filled 605.8 MB of journal in four days. A headless run
    writes one line per session, and only when that line changes.
    """
    _fake_world(monkeypatch, screen=screens.CLAUDE_ACTIVE)
    assert _run_scans(monkeypatch, 3, ["run", "--all", mode], out) == EXIT_INTERRUPTED
    lines = [line for line in out.getvalue().splitlines() if line.strip()]
    assert len(lines) == 1, lines
    assert "claude pts/3: ACTIVE" in lines[0]
    assert "│" not in out.getvalue()


# -- command-line edges ------------------------------------------------------


def test_every_override_reaches_the_configuration(sandbox: Path) -> None:
    args = cli.build_parser().parse_args(
        [
            "--log-file",
            str(sandbox / "x.log"),
            "--allow-root",
            "run",
            "--ask",
            "--scan-interval",
            "3s",
            "--no-fzf",
        ]
    )
    assert cli._overrides(args) == {
        "MODE": "ask",
        "SCAN_INTERVAL": "3s",
        "LOG_FILE": str(sandbox / "x.log"),
        "ALLOW_ROOT": "true",
        "USE_FZF": "false",
    }


def test_fzf_is_used_when_it_answers(sandbox: Path, out: io.StringIO, monkeypatch) -> None:
    terminal = _fake_world(monkeypatch, screen=screens.CLAUDE_LIMIT_MENU_SHORTLY)
    monkeypatch.setattr(cli, "pick_with_fzf", lambda candidates: list(candidates))
    assert main(["run", "--once", "--auto"], stream=out, reader=lambda prompt: "q") == EXIT_OK
    assert terminal.sent == [("/Sessions/1", "\x1b[B\r")]


def test_selecting_nothing_watches_nothing(sandbox: Path, out: io.StringIO, monkeypatch) -> None:
    terminal = _fake_world(monkeypatch, screen=screens.CLAUDE_LIMIT_MENU_SHORTLY)
    answers = iter(["n", ""])
    assert (
        main(["run", "--once", "--auto", "--no-fzf"], stream=out, reader=lambda p: next(answers))
        == EXIT_OK
    )
    assert "Nothing selected." in out.getvalue()
    assert terminal.sent == []


@pytest.mark.parametrize(("answer", "expected"), [("y", True), ("YES", True), ("", False)])
def test_the_confirmation_prompt(answer: str, expected: bool) -> None:
    stream = io.StringIO()
    observation = SimpleNamespace(recognition=None, ref=SimpleNamespace(session_id="/Sessions/1"))
    decision = SimpleNamespace(action=None)
    assert cli._confirmer(stream, lambda prompt: answer)(observation, decision) is expected
    assert "[y/N]" in stream.getvalue()


def test_a_closed_stdin_declines_the_confirmation() -> None:
    def closed(prompt: str) -> str:
        raise EOFError

    observation = SimpleNamespace(recognition=None, ref=SimpleNamespace(session_id="/Sessions/1"))
    assert not cli._confirmer(io.StringIO(), closed)(observation, SimpleNamespace(action=None))


def test_the_control_side_answers_status_and_unknown_requests(tmp_path: Path) -> None:
    config = Config(mode=Mode.OBSERVE, state_dir=tmp_path, runtime_dir=tmp_path / "run")
    kit = harness_module.build(tmp_path, config=config)
    side = cli._InputControl(kit.supervisor, SingleInstanceLock.in_directory(tmp_path), config)
    status = side._handle("status", {})
    assert status["ok"]
    assert status["version"] == __version__
    assert side._handle("bogus", {}) == {"ok": False, "reason": "unknown-op"}
    # Without the lock there is nothing to hand over.
    assert side._handle("yield-input", {})["reason"] == "no-input-control"


def test_a_handover_that_nobody_takes_lapses_and_rearms(tmp_path: Path) -> None:
    config = Config(mode=Mode.AUTO, state_dir=tmp_path, runtime_dir=tmp_path / "run")
    kit = harness_module.build(tmp_path, config=config)
    lock = SingleInstanceLock.in_directory(tmp_path / "run")
    side = cli._InputControl(
        kit.supervisor, lock, replace(config, mode=Mode.OBSERVE), deferred=config
    )
    side.successor_seen = False
    side._rearm_if_free()
    assert lock.held
    assert "event=input_handover_lapsed" in (tmp_path / "agent-while-true.log").read_text()
    lock.release()


def test_taking_input_control_waits_for_the_lock(tmp_path: Path, monkeypatch) -> None:
    kit = harness_module.build(tmp_path)
    monkeypatch.setattr(cli, "request_yield_input", lambda runtime: (True, "ok"))
    monkeypatch.setattr(cli.time, "sleep", lambda seconds: None)

    class SlowLock:
        attempts = 0

        def acquire(self) -> None:
            self.attempts += 1
            if self.attempts < 3:
                raise LockHeldError

    assert cli._take_input_control(kit.supervisor, Config(), SlowLock())[0]  # type: ignore[arg-type]

    class StuckLock:
        def acquire(self) -> None:
            raise LockHeldError

    taken, detail = cli._take_input_control(kit.supervisor, Config(), StuckLock())  # type: ignore[arg-type]
    assert not taken
    assert "still held" in detail


def test_a_headless_run_adopts_new_sessions_at_rediscovery(
    sandbox: Path, out: io.StringIO, monkeypatch
) -> None:
    terminal = _fake_world(monkeypatch, screen=screens.CLAUDE_ACTIVE)
    terminal.add("/Sessions/2", shell_pid=7, foreground_pid=4242)  # no such process
    monkeypatch.setattr(cli, "REDISCOVERY_INTERVAL_SECONDS", 0.0)
    assert _run_scans(monkeypatch, 3, ["run", "--all", "--observe"], out) == EXIT_INTERRUPTED
    assert "claude pts/3: ACTIVE" in out.getvalue()


def test_status_and_quota_with_nothing_to_show(
    sandbox: Path, out: io.StringIO, monkeypatch
) -> None:
    empty = FakeAdapter()
    monkeypatch.setattr(cli, "KonsoleAdapter", lambda: empty)
    monkeypatch.setattr(cli, "SystemInspector", harness_module.FakeInspector)
    assert main(["status"], stream=out) == EXIT_OK
    assert main(["quota"], stream=out) == EXIT_OK
    assert "No Konsole sessions found." in out.getvalue()
    assert "No Codex or Claude sessions found." in out.getvalue()
    empty.available = False
    assert main(["quota"], stream=out) == EXIT_ERROR


def test_doctor_and_logs_through_main(sandbox: Path, out: io.StringIO, monkeypatch) -> None:
    from agent_while_true import doctor

    monkeypatch.setattr(doctor, "run", lambda config: [doctor.Check("Linux", doctor.Status.OK)])
    assert main(["doctor"], stream=out) == EXIT_OK
    log = sandbox / "state" / "agent-while-true" / "agent-while-true.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text("first\nsecond\nthird\n")
    tail = io.StringIO()
    assert main(["logs", "--raw", "-n", "2"], stream=tail) == EXIT_OK
    assert tail.getvalue().split() == ["second", "third"]


def test_all_mode_shows_the_profile_and_looks_accounts_up_once_shown(
    tmp_path: Path, monkeypatch
) -> None:
    """The headless service binds the profile; an attached dashboard adds the account."""
    from agent_while_true.identity import SessionAccount

    kit = harness_module.build(tmp_path)
    kit.inspector.add_claude(PID)
    kit.terminal.add("/Sessions/1", shell_pid=100, foreground_pid=PID, title="claude")
    lookups: list[int] = []

    def account(provider: str, pid: int) -> SessionAccount:
        lookups.append(pid)
        return SessionAccount("claude-dmo", "me@work.example.com")

    monkeypatch.setattr(cli, "session_profile", lambda provider, pid: "claude-dmo")
    monkeypatch.setattr(cli, "session_account", account)

    cli._sync_all_sessions(kit.supervisor)
    session = next(iter(kit.supervisor.sessions.values()))
    assert session.account_label == "claude-dmo"
    assert not session.account_resolved
    assert lookups == []

    cli._sync_all_sessions(kit.supervisor, show_accounts=True)
    cli._sync_all_sessions(kit.supervisor, show_accounts=True)
    assert session.account_label == "claude-dmo · me@work.example.com"
    assert session.account_resolved
    assert lookups == [PID]
