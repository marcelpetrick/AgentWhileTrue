# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A continuation that worked is recorded as such, whatever came in between.

An observe period must not leave a timed retry unverifiable, and a permission
box that auto-yes leaves to the operator still shows an agent past its limit.
"""

from dataclasses import replace
from pathlib import Path

import pytest

from agent_while_true.config import Mode
from agent_while_true.fsm import _recovery_progress
from agent_while_true.providers import CLAUDE
from agent_while_true.states import ActionState
from tests import screens
from tests.test_action_settlement import _sent_codex_retry
from tests.test_codex_retry import COMPOSER, NOW
from tests.test_fsm import SESSION

DANGEROUS_CODEX_BOX = [
    row.replace("$ echo hello world", "$ sudo echo hello world")
    for row in screens.CODEX_APPROVAL_EXEC_0_162_1
]


@pytest.mark.parametrize(
    "screen",
    [["• Working", "", COMPOSER], screens.CODEX_APPROVAL_EXEC_0_162_1],
    ids=["working", "permission-box"],
)
def test_an_observe_period_still_verifies_a_sent_timed_retry(
    tmp_path: Path, screen: list[str]
) -> None:
    kit, session = _sent_codex_retry(tmp_path)
    store = kit.supervisor.store
    episode, action = session.retry_episode_key, session.pending_key
    kit.terminal.set_screen(SESSION, ["• Working", "", COMPOSER])
    kit.supervisor.config = replace(kit.supervisor.config, mode=Mode.OBSERVE)
    durable = store.path.read_bytes()
    for _ in range(4):
        kit.clock.advance(4)
        kit.supervisor.tick()
    assert store.path.read_bytes() == durable
    assert store.records[action].state is ActionState.SENT

    kit.supervisor.config = replace(kit.supervisor.config, mode=Mode.AUTO)
    kit.terminal.set_screen(SESSION, screen)
    reasons = []
    for _ in range(3):
        kit.clock.advance(4)
        reasons.append(kit.supervisor.tick()[0].reason)

    assert "resume-verified" in reasons
    assert not kit.supervisor.action_in_flight(session)
    assert store.records[action].state is ActionState.VERIFIED
    settled = store.get_episode(episode)
    assert (settled.completed, settled.pending_key) == (True, "")
    assert len(kit.sent) == 1


def test_a_vetoed_permission_box_verifies_the_retry_but_is_never_answered(
    tmp_path: Path,
) -> None:
    kit, session = _sent_codex_retry(tmp_path)
    kit.terminal.set_screen(SESSION, DANGEROUS_CODEX_BOX)
    kit.clock.advance(1)
    assert kit.supervisor.tick()[0].reason == "verifying"
    kit.clock.advance(3)
    assert kit.supervisor.tick()[0].reason == "resume-verified"
    assert kit.supervisor.activity.budget_restarts == 1

    assert session.approval_danger == "privilege"
    assert kit.supervisor.approve_pending() == {}
    assert len(kit.sent) == 1


def test_a_vetoed_claude_box_is_progress_too() -> None:
    box = [row.replace("cd /home", "sudo cd /home") for row in screens.CLAUDE_APPROVAL_YES_NO]
    recognition = CLAUDE.recognise(box, now=NOW)
    assert recognition.approval_danger
    assert not recognition.approval_prompt
    assert _recovery_progress(recognition)
    # Without a recognised frame the same state proves nothing.
    assert not _recovery_progress(replace(recognition, approval_danger=""))
