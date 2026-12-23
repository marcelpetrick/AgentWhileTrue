# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The p key: tell every agent tab to stop before the laptop hibernates.

Maintainer request 2026-12-08: ``p`` sends one fixed message to every Claude
and Codex tab, unconditionally - drafts, busy agents, spent quota, unwatched
tabs and a paused dashboard included. Only the process gate stays (an
identity-bound, automatable agent; no observe mode), and a screen showing a
numbered menu is skipped because Enter there would pick an item.
"""

import io
import os
import re
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from agent_while_true import cli
from agent_while_true.config import Config, Mode
from agent_while_true.fsm import HIBERNATE_MESSAGE, WHOLE_WINDOW_ROWS, whip_keystrokes
from agent_while_true.lock import SingleInstanceLock
from agent_while_true.quota import Availability
from agent_while_true.ui import render_status
from tests import harness as harness_module
from tests import screens
from tests.pty_dashboard import Dashboard
from tests.test_approval_capture_boundary import RecordingTerminal

CLAUDE = "/Sessions/1"
CODEX = "/Sessions/2"
SENT = whip_keystrokes(HIBERNATE_MESSAGE)


def _kit(tmp_path: Path, *, mode: Mode = Mode.AUTO, claude=None, codex=None):
    kit = harness_module.build(tmp_path, mode=mode)
    claude_info = kit.inspector.add_claude(4101)
    codex_info = kit.inspector.add_codex(4202)
    claude_ref = kit.terminal.add(
        CLAUDE,
        shell_pid=100,
        foreground_pid=4101,
        screen=list(claude or screens.CLAUDE_ACTIVE),
        title="api : claude",
    )
    codex_ref = kit.terminal.add(
        CODEX,
        shell_pid=200,
        foreground_pid=4202,
        screen=list(codex or screens.CODEX_ACTIVE),
        title="web : codex",
    )
    kit.supervisor.select(claude_ref, claude_info.identity, "claude", "api : claude")
    kit.supervisor.select(codex_ref, codex_info.identity, "codex", "web : codex")
    return kit, claude_ref.key(), codex_ref.key()


def _log(tmp_path: Path) -> str:
    return (tmp_path / "agent-while-true.log").read_text(encoding="utf-8")


def test_the_message_is_the_maintainers_text_verbatim() -> None:
    assert HIBERNATE_MESSAGE == (
        "stop the work, stop the background worker, i must hibernate. do this now!"
    )
    assert HIBERNATE_MESSAGE.isascii()
    assert HIBERNATE_MESSAGE.isprintable()


def test_every_agent_tab_receives_the_message_once(tmp_path: Path) -> None:
    kit, claude, codex = _kit(tmp_path)

    assert kit.supervisor.hibernate() == {claude: "delivered", codex: "delivered"}
    assert kit.sent == [(CLAUDE, SENT), (CODEX, SENT)]
    log = _log(tmp_path)
    assert log.count("event=hibernate_sent") == 2
    assert HIBERNATE_MESSAGE not in log


@pytest.mark.parametrize(
    ("claude", "codex"),
    [
        (screens.CLAUDE_DRAFT, screens.CODEX_DRAFT),
        (screens.CLAUDE_SESSION_LIMIT, screens.CODEX_USAGE_LIMIT),
        (screens.CLAUDE_IDLE_COMPOSER, screens.CODEX_0_158_WORKING),
    ],
    ids=["draft", "limit-banner", "idle-and-working"],
)
def test_drafts_limits_and_busy_agents_get_it_unconditionally(
    tmp_path: Path, claude: list[str], codex: list[str]
) -> None:
    kit, claude_key, codex_key = _kit(tmp_path, claude=claude, codex=codex)

    assert kit.supervisor.hibernate() == {claude_key: "delivered", codex_key: "delivered"}
    assert len(kit.sent) == 2


def test_spent_quota_and_actions_in_flight_do_not_block_it(tmp_path: Path) -> None:
    kit, claude, codex = _kit(tmp_path)
    kit.supervisor.store.plan("resume-1", provider="codex", session=codex, process="p")
    kit.supervisor.sessions[codex].pending_key = "resume-1"
    kit.quota["codex"].availability = Availability.EXHAUSTED

    assert kit.supervisor.hibernate() == {claude: "delivered", codex: "delivered"}


@pytest.mark.parametrize(
    ("claude", "codex"),
    [
        (screens.CLAUDE_LIMIT_MENU, screens.CODEX_0_167_KEEP_MODEL_DIALOG),
        (screens.CLAUDE_APPROVAL_YES_NO, screens.CODEX_APPROVAL_EXEC_0_173_0),
    ],
    ids=["paid-and-model-menus", "permission-boxes"],
)
def test_a_numbered_menu_is_never_answered_by_the_message(
    tmp_path: Path, claude: list[str], codex: list[str]
) -> None:
    kit, claude_key, codex_key = _kit(tmp_path, claude=claude, codex=codex)

    assert kit.supervisor.hibernate() == {
        claude_key: "menu-on-screen",
        codex_key: "menu-on-screen",
    }
    assert kit.sent == []


def test_an_unknown_menu_with_its_cursor_on_an_item_is_skipped(tmp_path: Path) -> None:
    menu = ["  Pick one", "", "  \u203a 1. Something new", "    2. Something else", ""]
    kit, claude, codex = _kit(tmp_path, codex=menu)

    assert kit.supervisor.hibernate() == {claude: "delivered", codex: "menu-on-screen"}


@pytest.mark.parametrize("visible_lines", [1, 2, 40])
def test_a_menu_cursor_above_the_configured_tail_is_still_a_menu(
    tmp_path: Path, visible_lines: int
) -> None:
    menu = ["  \u203a 1. Something new", *["    more"] * 45, "    2. Something else"]
    kit, _, codex = _kit(tmp_path, codex=menu)
    kit.supervisor.config = replace(kit.supervisor.config, visible_lines=visible_lines)

    assert kit.supervisor.hibernate()[codex] == "menu-on-screen"
    assert [session for session, _ in kit.sent] == [CLAUDE]


def test_the_menu_check_reads_the_whole_window(tmp_path: Path) -> None:
    kit, _, _ = _kit(tmp_path)
    terminal = RecordingTerminal(kit.terminal)
    kit.supervisor.terminal = terminal

    assert set(kit.supervisor.hibernate().values()) == {"delivered"}
    assert terminal.reads == [40, WHOLE_WINDOW_ROWS] * 2


def test_observe_mode_types_nothing(tmp_path: Path) -> None:
    kit, claude, codex = _kit(tmp_path, mode=Mode.OBSERVE)

    assert kit.supervisor.hibernate() == {claude: "observe-mode", codex: "observe-mode"}
    assert kit.sent == []


def test_a_shell_or_a_swapped_process_never_hears_it(tmp_path: Path) -> None:
    kit, claude, codex = _kit(tmp_path)
    kit.inspector.add_shell(5000, tty="pts/3")
    kit.terminal.set_foreground(CLAUDE, 5000)

    def shell_takes_over(session_id: str) -> None:
        if session_id == CODEX:
            kit.terminal.set_foreground(CODEX, 5000)

    kit.terminal.after_read = shell_takes_over

    assert kit.supervisor.hibernate() == {
        claude: "process-identity-changed",
        codex: "process-identity-changed",
    }
    assert kit.sent == []


def test_a_failed_send_is_reported(tmp_path: Path) -> None:
    kit, _, _ = _kit(tmp_path)
    kit.terminal.send_fails = True

    assert set(kit.supervisor.hibernate().values()) == {"send-failed:TerminalUnavailableError"}


def test_unwatched_agent_tabs_are_reached_too(tmp_path: Path) -> None:
    kit, _, _ = _kit(tmp_path)
    stranger = kit.inspector.add_claude(4303, start_time=999, tty="pts/9")
    ref = kit.terminal.add(
        "/Sessions/3", shell_pid=300, foreground_pid=4303, screen=list(screens.CLAUDE_DRAFT)
    )

    results = kit.supervisor.hibernate(others=[(ref, stranger.identity, "claude")])

    assert results[ref.key()] == "delivered"
    assert ("/Sessions/3", SENT) in kit.sent


def _broadcast(tmp_path: Path, kit, *, hold: bool) -> str:
    lock = SingleInstanceLock.in_directory(tmp_path / "runtime")
    if hold:
        lock.acquire()
    try:
        return cli._broadcast_hibernate(kit.supervisor, lock, kit.supervisor.config)
    finally:
        if hold:
            lock.release()


def test_the_dashboard_summary_counts_reached_and_skipped_tabs(tmp_path: Path) -> None:
    kit, _, _ = _kit(tmp_path, codex=screens.CODEX_APPROVAL_EXEC_0_173_0)

    note = _broadcast(tmp_path, kit, hold=True)

    assert note == "hibernate message sent to 1/2 agent tabs; skipped 1x menu-on-screen"
    assert "event=hibernate_requested" in _log(tmp_path)


def test_a_watcher_without_input_control_sends_nothing(tmp_path: Path) -> None:
    kit, _, _ = _kit(tmp_path)

    assert "not sent" in _broadcast(tmp_path, kit, hold=False)
    assert kit.sent == []


class _Tty(io.StringIO):
    def isatty(self) -> bool:
        return True


def test_p_in_a_paused_dashboard_still_reaches_every_agent(tmp_path: Path, monkeypatch) -> None:
    """s suspends; p is one explicit keypress and works while paused."""
    kit, _, _ = _kit(tmp_path)
    pressed = iter(["s", "p", "q"])
    size = os.terminal_size((120, 40))
    monkeypatch.setattr(cli.shutil, "get_terminal_size", lambda fallback=None: size)
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(cli.TerminalKeys, "read", lambda self, timeout: next(pressed))
    monkeypatch.setattr(cli.HealthMonitor, "start", lambda self: None)
    stream = _Tty()
    args = cli.build_parser().parse_args(["run", "--auto", "--no-color"])
    lock = SingleInstanceLock.in_directory(tmp_path / "runtime")
    lock.acquire()
    kit.sent.clear()
    try:
        assert cli._loop(kit.supervisor, kit.supervisor.config, args, stream, lock) == cli.EXIT_OK
    finally:
        lock.release()

    assert [session for session, text in kit.sent if text == SENT] == [CLAUDE, CODEX]
    assert "hibernate message sent to 2/2 agent tabs" in stream.getvalue()


def test_the_header_and_help_name_both_keys() -> None:
    now = datetime(2026, 12, 8, tzinfo=UTC)
    frame = render_status([], now=now, config=Config(), show_help=True, width=168)
    assert "p hibernate  s suspend  w whip" in frame
    assert "p       hibernate" in frame
    assert "s       suspend/resume" in frame
    assert frame.splitlines()[-1].startswith("└ p hibernate  s suspend")


@pytest.mark.parametrize(
    ("width", "hint"),
    [
        (120, "p hibernate  s suspend  j/k scroll  g/G top/end  x redact  h help  q quit"),
        (60, "p hibernate  s suspend  j/k scroll  h help  q quit"),
        (40, "p s j/k g/G h q"),
    ],
)
def test_the_bottom_bar_names_hibernate_and_suspend_at_every_width(width: int, hint: str) -> None:
    now = datetime(2026, 12, 8, tzinfo=UTC)
    bottom = render_status([], now=now, config=Config(), width=width).splitlines()[-1]
    assert bottom.startswith("└ " + hint)


def _flat(text: str) -> str:
    """The dashboard text without colours, box borders or wrapping."""
    plain = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", text)
    return " ".join(plain.replace("│", " ").split())


@pytest.mark.e2e
def test_real_pty_suspends_on_s_and_hibernates_on_p(tmp_path: Path) -> None:
    dashboard = Dashboard(
        tmp_path, "--no-color", driver=Path(__file__).with_name("pty_hibernate.py")
    )
    try:
        dashboard.read_until(lambda text: "p hibernate" in _flat(text))
        dashboard.press("s")
        dashboard.read_until(lambda text: "PAUSED" in text)
        start = len(dashboard.text)
        dashboard.press("p")
        dashboard.read_until(
            lambda text: (
                "hibernate message sent to 2/3 agent tabs; skipped 1x menu-on-screen"
                in _flat(text[start:])
            ),
            timeout=20,
        )
    finally:
        assert dashboard.quit() == 0
