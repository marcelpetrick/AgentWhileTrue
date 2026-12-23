# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A permission box auto-yes keeps refusing is logged once, not on every scan.

The gate itself runs again each time, so the box is still answered as soon as
the reason is gone.
"""

from dataclasses import replace
from pathlib import Path

import pytest

from agent_while_true import providers
from agent_while_true.states import ActionState
from tests import harness, screens
from tests.test_approval_diagnostics import _kit
from tests.test_claude_timed_resume import RESET, _setup, _until

TAB = "/Sessions/1"
REFUSED = "event=approval_refused "


def _scan(kit, count: int = 5) -> list[str]:
    reasons = []
    for _ in range(count):
        kit.clock.advance(2)
        kit.supervisor.tick()
        reasons.extend(kit.supervisor.approve_pending().values())
    return reasons


def _log(tmp_path: Path) -> str:
    return (tmp_path / "agent-while-true.log").read_text()


def _status(kit, session) -> str:
    kit.supervisor.report_approval_status(auto_yes=True, paused=False, input_control=True)
    return session.approval_status


def _conflicting() -> list[str]:
    screen = list(screens.CLAUDE_APPROVAL_YES_NO)
    screen.insert(2, "Switch to another model")
    return screen


def test_a_conflicting_box_is_refused_in_the_log_once(tmp_path: Path) -> None:
    kit, _session = _kit(tmp_path)
    kit.terminal.set_screen(TAB, _conflicting())

    assert _scan(kit) == ["no-exact-approval-prompt"] * 5
    assert _log(tmp_path).count(REFUSED) == 1
    assert kit.sent == []


def test_a_codex_command_quoting_a_limit_is_refused_in_the_log_once(tmp_path: Path) -> None:
    kit = harness.build(tmp_path)
    info = kit.inspector.add_codex(4201)
    screen = [
        line.replace("echo hello world", 'rg "Usage limit reached" src')
        for line in screens.CODEX_APPROVAL_EXEC_0_162_1
    ]
    ref = kit.terminal.add(TAB, shell_pid=100, foreground_pid=info.pid, screen=screen)
    kit.supervisor.select(ref, info.identity, "codex", "synthetic")

    assert _scan(kit) == ["no-exact-approval-prompt"] * 5
    assert _log(tmp_path).count(REFUSED) == 1
    assert kit.sent == []


def test_a_new_agent_in_the_tab_is_reported_once_and_never_looks_eligible(tmp_path: Path) -> None:
    kit, session = _kit(tmp_path)
    replacement = kit.inspector.add_claude(4999, start_time=999)
    kit.terminal.set_foreground(TAB, replacement.pid)

    assert _scan(kit) == ["process-identity-changed"] * 5
    assert _log(tmp_path).count(REFUSED) == 1
    assert _status(kit, session) == "process-identity-changed"
    assert kit.sent == []


def test_an_agent_that_is_not_automatable_is_reported_once(tmp_path: Path) -> None:
    kit, session = _kit(tmp_path)
    info = kit.inspector.processes[4101]
    kit.inspector.processes[4101] = replace(info, environ_readable=False)

    reasons = _scan(kit)
    assert reasons == ["not-automatable:environ-unreadable"] * 5
    assert _log(tmp_path).count(REFUSED) == 1
    assert _status(kit, session) == reasons[0]
    assert kit.sent == []

    kit.inspector.processes[4101] = info
    kit.supervisor.tick()
    assert _status(kit, session) == "eligible-on-next-scan"


def test_an_unsettled_action_is_reported_once_and_the_box_answered_afterwards(
    tmp_path: Path,
) -> None:
    kit, session = _kit(tmp_path)
    store = kit.supervisor.store
    store.plan(
        "pending", provider="claude", session=session.ref.key(), process=session.describe_process()
    )
    session.pending_key = "pending"
    assert _scan(kit) == ["action-in-flight"] * 5
    assert _log(tmp_path).count(REFUSED) == 1

    store.mark("pending", ActionState.FAILED)
    assert _scan(kit, 1) == ["approved"]
    assert _log(tmp_path).count("event=approval_sent ") == 1


@pytest.mark.parametrize("change", ["left-the-screen", "other-box", "other-reason"])
def test_a_new_box_or_a_new_reason_is_logged_again(tmp_path: Path, change: str) -> None:
    kit, session = _kit(tmp_path)
    kit.terminal.set_screen(TAB, _conflicting())
    _scan(kit, 2)
    if change == "left-the-screen":
        kit.terminal.set_screen(TAB, screens.CLAUDE_IDLE_COMPOSER)
        _scan(kit, 1)
        kit.terminal.set_screen(TAB, _conflicting())
    elif change == "other-box":
        kit.terminal.set_screen(
            TAB, [line.replace("make", "ninja").replace("ls ", "ls -l ") for line in _other_box()]
        )
    else:
        kit.supervisor.store.plan(
            "pending",
            provider="claude",
            session=session.ref.key(),
            process=session.describe_process(),
        )
        session.pending_key = "pending"
    _scan(kit, 2)

    assert _log(tmp_path).count(REFUSED) == 2
    assert kit.sent == []


def _other_box() -> list[str]:
    """The same frame around another command, still beside the conflicting row."""
    screen = _conflicting()
    question = next(row for row, line in enumerate(screen) if "Do you want" in line)
    screen.insert(question - 2, "   │ echo another command")
    return screen


def test_approval_and_resume_events_name_the_pattern_table(tmp_path: Path) -> None:
    """After a provider update the log says which table produced a decision."""
    expected = f"patterns={providers.CLAUDE.patterns_version}"
    kit, _session = _kit(tmp_path)
    kit.terminal.set_screen(TAB, _conflicting())
    _scan(kit, 1)
    kit.terminal.set_screen(TAB, screens.CLAUDE_APPROVAL_YES_NO)
    _scan(kit, 1)
    # Nothing on screen names a reset here, so the resume gate refuses it.
    kit.terminal.set_screen(TAB, screens.CLAUDE_LIMIT_MENU_WITHOUT_BANNER)
    _scan(kit, 1)
    resumed, _ = _setup(tmp_path)
    resumed.supervisor.tick()
    _until(resumed, RESET.replace(minute=11))

    lines = _log(tmp_path).splitlines()
    for event in ("approval_refused", "approval_sent", "resume_refused", "resume_sent"):
        found = [line for line in lines if f"event={event} " in line]
        assert found, event
        assert all(expected in line for line in found), event
