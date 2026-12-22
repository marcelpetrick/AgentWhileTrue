# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The y key: an auto-yes toggle that is visible, on in full auto by default, and gated."""

import io
import os
from datetime import UTC, datetime
from pathlib import Path

import pytest

from agent_while_true import cli
from agent_while_true.config import Config, Mode
from agent_while_true.fsm import APPROVAL_RECHECK_SECONDS
from agent_while_true.lock import SingleInstanceLock
from agent_while_true.tui import DashboardState
from agent_while_true.ui import render_status, toggles_line
from tests import harness as harness_module
from tests import screens
from tests.pty_dashboard import Dashboard

CLAUDE = "/Sessions/1"


class InteractiveOutput(io.StringIO):
    def isatty(self) -> bool:
        return True


def _kit(tmp_path: Path, mode: Mode, screen: list[str], *, at_start: bool = False):
    # Most cases exercise the y key itself, so they start with the switch off.
    kit = harness_module.build(tmp_path, config=Config(mode=mode, auto_yes_at_start=at_start))
    info = kit.inspector.add_claude(4101)
    ref = kit.terminal.add(CLAUDE, shell_pid=100, foreground_pid=4101, screen=list(screen))
    kit.supervisor.select(ref, info.identity, "claude", "api : claude")
    return kit


def _run(
    tmp_path, monkeypatch, kit, keys: list[str], *, hold_lock: bool, read_patched: bool = False
) -> str:
    pressed = iter(keys)
    size = os.terminal_size((120, 40))
    monkeypatch.setattr(cli.shutil, "get_terminal_size", lambda fallback=None: size)
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True)
    if not read_patched:
        monkeypatch.setattr(cli.TerminalKeys, "read", lambda self, timeout: next(pressed))
    monkeypatch.setattr(cli.HealthMonitor, "start", lambda self: None)
    stream = InteractiveOutput()
    flag = "--auto" if kit.supervisor.config.mode is Mode.AUTO else "--observe"
    args = cli.build_parser().parse_args(["run", flag, "--no-color"])
    lock = SingleInstanceLock.in_directory(tmp_path / "runtime")
    if hold_lock:
        lock.acquire()
    assert cli._loop(kit.supervisor, kit.supervisor.config, args, stream, lock) == cli.EXIT_OK
    return stream.getvalue()


@pytest.mark.parametrize("key", ["y", "Y"])
def test_y_toggles_auto_yes_and_reports_each_switch(key: str) -> None:
    dashboard = DashboardState.from_interval(1.0)
    assert dashboard.auto_yes is False

    dashboard.handle(key)
    assert dashboard.auto_yes is True
    assert dashboard.consume_auto_yes_toggle() is True
    assert dashboard.consume_auto_yes_toggle() is False

    dashboard.handle(key)
    assert dashboard.auto_yes is False


def test_the_toggle_line_says_what_auto_yes_will_do() -> None:
    auto, observe = Config(mode=Mode.AUTO), Config(mode=Mode.OBSERVE)

    assert "auto-yes on permission prompts: OFF" in toggles_line([], auto, auto_yes=False)
    assert "ON - approves all but dangerous" in toggles_line([], auto, auto_yes=True)
    assert "ON, inert: observe mode sends nothing" in toggles_line([], observe, auto_yes=True)
    ask = Config(mode=Mode.ASK)
    assert "ON, inert: ask mode confirms each action" in toggles_line([], ask, auto_yes=True)


@pytest.mark.parametrize(
    ("config", "shown"),
    [
        (Config(mode=Mode.OBSERVE), "[A] auto-resume on limit: OFF"),
        (Config(mode=Mode.ASK), "[A] auto-resume on limit: ASK each"),
        (Config(mode=Mode.AUTO), "[A] auto-resume on limit: ON (Claude)"),
    ],
    ids=["observe", "ask", "auto"],
)
def test_both_switches_are_shown_side_by_side(config: Config, shown: str) -> None:
    line = toggles_line([], config, auto_yes=False)

    assert line.startswith(shown)
    assert "[y] auto-yes on permission prompts: OFF" in line


def test_the_dashboard_shows_the_toggle_its_key_and_its_help(tmp_path: Path) -> None:
    kit = _kit(tmp_path, Mode.AUTO, screens.CLAUDE_APPROVAL_YES_NO)
    kit.supervisor.tick()
    frame = render_status(
        kit.supervisor.sessions.values(),
        now=datetime.now(UTC),
        config=kit.supervisor.config,
        show_help=True,
        width=200,
    )

    assert "[y] auto-yes on permission prompts: OFF   waiting for approval: 1" in frame
    assert "y auto-yes" in frame
    assert "y       toggle auto-yes" in frame
    assert "APPROVAL_PENDING" in frame


def test_pressing_y_answers_the_waiting_prompt(tmp_path: Path, monkeypatch) -> None:
    kit = _kit(tmp_path, Mode.AUTO, screens.CLAUDE_APPROVAL_YES_NO)

    output = _run(tmp_path, monkeypatch, kit, ["y", "", "q"], hold_lock=True)

    assert kit.sent == [(CLAUDE, "\r")]
    # The switch rescans at once, so the approval summary is what is drawn.
    assert "auto-yes approved 1/1 permission prompt(s)" in output
    log = (tmp_path / "agent-while-true.log").read_text(encoding="utf-8")
    assert "auto_yes_toggled enabled=true" in log.lower()
    assert "approval_sent" in log
    # At 120 columns the explanation makes room for the waiting count.
    assert "auto-yes on permission prompts: ON   waiting for approval: " in output


def test_a_prompt_that_stays_gets_one_more_enter_then_waits(tmp_path: Path, monkeypatch) -> None:
    """y, then rescans spaced past the settle delay: two Enters, then a note."""
    kit = _kit(tmp_path, Mode.AUTO, screens.CLAUDE_APPROVAL_STAYED_2_1_285)
    keys = iter(["y", "r", "r", "r", "d", "q"])

    def press(self, timeout):
        key = next(keys)
        if key == "r":
            kit.clock.advance(APPROVAL_RECHECK_SECONDS)
        return key

    monkeypatch.setattr(cli.TerminalKeys, "read", press)
    output = _run(tmp_path, monkeypatch, kit, [], hold_lock=True, read_patched=True)

    assert kit.sent == [(CLAUDE, "\r"), (CLAUDE, "\r")]
    assert "auto-yes pressed Enter again on 1 permission prompt(s) that stayed" in output
    assert "refused 1x unanswered-after-resend" in output
    assert "auto-yes pressed Enter twice and it stayed - answer it in its tab" in output


def test_switching_y_off_and_on_grants_a_stuck_prompt_no_third_enter(
    tmp_path: Path, monkeypatch
) -> None:
    kit = _kit(tmp_path, Mode.AUTO, screens.CLAUDE_APPROVAL_STAYED_2_1_285)
    keys = iter(["y", "r", "r", "y", "y", "r", "r", "q"])

    def press(self, timeout):
        key = next(keys)
        if key == "r":
            kit.clock.advance(APPROVAL_RECHECK_SECONDS)
        return key

    monkeypatch.setattr(cli.TerminalKeys, "read", press)
    _run(tmp_path, monkeypatch, kit, [], hold_lock=True, read_patched=True)

    assert kit.sent == [(CLAUDE, "\r"), (CLAUDE, "\r")]
    log = (tmp_path / "agent-while-true.log").read_text(encoding="utf-8")
    assert log.count("auto_yes_toggled") == 3
    assert log.count("reason=unanswered-after-resend") == 1


def test_the_last_event_row_separates_answers_and_second_enters() -> None:
    assert cli._approval_summary({"a": "approved", "b": "resent"}) == (
        "auto-yes approved 1/1 permission prompt(s); "
        "auto-yes pressed Enter again on 1 permission prompt(s) that stayed"
    )
    assert cli._approval_summary({"a": "resent"}) == (
        "auto-yes pressed Enter again on 1 permission prompt(s) that stayed"
    )
    assert cli._approval_summary({"a": "unanswered-after-resend"}) == (
        "auto-yes approved 0/1 permission prompt(s); refused 1x unanswered-after-resend"
    )


def test_without_the_key_nothing_is_approved(tmp_path: Path, monkeypatch) -> None:
    kit = _kit(tmp_path, Mode.AUTO, screens.CLAUDE_APPROVAL_YES_NO)

    output = _run(tmp_path, monkeypatch, kit, ["", "", "q"], hold_lock=True)

    assert kit.sent == []
    assert "auto-yes on permission prompts: OFF" in output
    log = (tmp_path / "agent-while-true.log").read_text()
    assert "event=approval_status " in log
    assert "auto_yes=false mode=auto paused=false input_control=true reason=auto-yes-off" in log


def test_full_auto_starts_with_auto_yes_on_and_answers_once(tmp_path: Path, monkeypatch) -> None:
    kit = _kit(tmp_path, Mode.AUTO, screens.CLAUDE_APPROVAL_YES_NO, at_start=True)

    output = _run(tmp_path, monkeypatch, kit, ["", "q"], hold_lock=True)

    assert kit.sent == [(CLAUDE, "\r")]
    assert "auto-yes on permission prompts: ON" in output
    log = (tmp_path / "agent-while-true.log").read_text()
    assert "event=auto_yes_toggled enabled=true source=start" in log


def test_y_switches_the_start_default_off_for_this_run(tmp_path: Path, monkeypatch) -> None:
    kit = _kit(tmp_path, Mode.AUTO, screens.CLAUDE_IDLE_COMPOSER, at_start=True)
    pressed = iter(["y", "prompt", "", "q"])

    def press(self, timeout: float) -> str:
        key = next(pressed)
        if key == "prompt":
            kit.terminal.set_screen(CLAUDE, list(screens.CLAUDE_APPROVAL_YES_NO))
            return ""
        return key

    monkeypatch.setattr(cli.TerminalKeys, "read", press)
    output = _run(tmp_path, monkeypatch, kit, [], hold_lock=True, read_patched=True)

    assert kit.sent == []
    assert "auto-yes off: permission prompts wait for you" in output


@pytest.mark.parametrize("mode", [Mode.OBSERVE, Mode.ASK])
def test_observe_and_ask_never_start_with_auto_yes(tmp_path: Path, monkeypatch, mode: Mode) -> None:
    kit = _kit(tmp_path, mode, screens.CLAUDE_APPROVAL_YES_NO, at_start=True)

    output = _run(tmp_path, monkeypatch, kit, ["", "q"], hold_lock=mode is Mode.ASK)

    assert kit.sent == []
    assert "auto-yes on permission prompts: OFF" in output
    assert "source=start" not in (tmp_path / "agent-while-true.log").read_text()


def test_auto_yes_at_start_is_a_config_key() -> None:
    from agent_while_true.config import _apply

    assert Config().auto_yes_at_start is True
    assert not _apply(Config(), {"AUTO_YES_AT_START": "false"}, "test").auto_yes_at_start


def test_pausing_updates_approval_diagnostics_without_scanning(tmp_path: Path, monkeypatch) -> None:
    kit = _kit(tmp_path, Mode.AUTO, screens.CLAUDE_APPROVAL_YES_NO)
    _run(tmp_path, monkeypatch, kit, ["s", "y", "d", "q"], hold_lock=True)
    log = (tmp_path / "agent-while-true.log").read_text()
    assert "auto_yes=true mode=auto paused=true input_control=true reason=dashboard-paused" in log
    assert kit.sent == []


def test_pressing_y_twice_switches_it_off_again(tmp_path: Path, monkeypatch) -> None:
    kit = _kit(tmp_path, Mode.AUTO, screens.CLAUDE_IDLE_COMPOSER)

    output = _run(tmp_path, monkeypatch, kit, ["y", "y", "", "q"], hold_lock=True)

    assert "auto-yes off: permission prompts wait for you" in output
    kit.terminal.set_screen(CLAUDE, list(screens.CLAUDE_APPROVAL_YES_NO))
    assert kit.sent == []


def test_without_input_control_auto_yes_stays_inert(tmp_path: Path, monkeypatch) -> None:
    kit = _kit(tmp_path, Mode.OBSERVE, screens.CLAUDE_APPROVAL_YES_NO)

    output = _run(tmp_path, monkeypatch, kit, ["y", "", "q"], hold_lock=False)

    assert kit.sent == []
    assert "auto-yes on, but observe mode sends nothing" in output
    assert "auto-yes on permission prompts: ON, inert   waiting for approval: 1" in output


@pytest.mark.e2e
def test_the_real_dashboard_toggles_auto_yes_with_y(tmp_path: Path) -> None:
    """The real CLI on a pseudo-terminal, offline and without Konsole.

    A frame reaches the pseudo-terminal in chunks, so each step waits for the
    very rows it asserts - the header and the last-event row - rather than for
    one and then reading the other before it has arrived.
    """
    dashboard = Dashboard(tmp_path)
    dashboard.read_until(
        lambda text: (
            "auto-yes on permission prompts: OFF" in text
            and "[A] auto-resume on limit: OFF" in text
        )
    )

    start = len(dashboard.text)
    dashboard.press("y")
    dashboard.read_until(
        lambda text: (
            "auto-yes on permission prompts: ON, inert   waiting" in text[start:]
            and "auto-yes on, but observe mode sends nothing" in text[start:]
        )
    )

    start = len(dashboard.text)
    dashboard.press("y")
    dashboard.read_until(
        lambda text: (
            "auto-yes on permission prompts: OFF" in text[start:]
            and "auto-yes off: permission prompts wait for you" in text[start:]
        )
    )
    assert dashboard.quit() == 0


def test_shift_a_starts_full_auto_with_auto_yes_on(tmp_path: Path) -> None:
    """Arming full auto in the real dashboard also arms auto-yes, both shown in the header."""
    dashboard = Dashboard(tmp_path)
    dashboard.read_until(lambda text: "auto-yes on permission prompts: OFF" in text)

    start = len(dashboard.text)
    dashboard.press("A")
    dashboard.read_until(
        lambda text: (
            "[A] auto-resume on limit: ON (Claude + Codex)" in text[start:]
            and "auto-yes on permission prompts: ON   waiting for approval" in text[start:]
        )
    )
    assert dashboard.quit() == 0


def test_shift_a_keeps_auto_yes_off_once_y_switched_it(tmp_path: Path, monkeypatch) -> None:
    kit = _kit(tmp_path, Mode.OBSERVE, screens.CLAUDE_APPROVAL_YES_NO, at_start=True)

    output = _run(tmp_path, monkeypatch, kit, ["y", "y", "A", "", "q"], hold_lock=False)

    last_frame = output.split(cli.CLEAR_SCREEN)[-1]
    assert kit.sent == []
    assert "[A] auto-resume on limit: ON" in last_frame
    assert "auto-yes on permission prompts: OFF" in last_frame
