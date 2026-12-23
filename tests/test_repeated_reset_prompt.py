# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A second limit can end in a reset prompt that looks exactly like the first.

The prompt's fingerprint need not contain the limit's own clock. A verified
Enter therefore blocks that prompt only until another limit was observed; an
unsettled Enter, or a prompt without a new limit, stays blocked.
"""

from pathlib import Path

import pytest

from agent_while_true.config import Config, Mode, Policy
from agent_while_true.quota import Availability
from agent_while_true.states import ActionState
from tests import harness as harness_module
from tests import screens
from tests.test_claude_2_1_341_reset_enter import NOW
from tests.test_fsm import PID, SESSION, _claude_session


def _show(kit, screen: list[str]) -> str:
    kit.terminal.set_screen(SESSION, list(screen))
    kit.clock.advance(10)
    harness_module.refresh_quota(kit)
    return kit.supervisor.tick()[0].reason


def test_a_new_limit_with_the_same_prompt_is_resumed_within_its_budget(tmp_path: Path) -> None:
    kit, ref = _claude_session(tmp_path)
    assert kit.supervisor.tick()[0].reason == "resume-sent"
    key = kit.supervisor.sessions[ref.key()].pending_key
    budget = kit.supervisor.config.max_resume_attempts
    for _ in range(budget - 1):
        assert _show(kit, screens.CLAUDE_ACTIVE) == "resume-verified"
        _show(kit, screens.CLAUDE_SESSION_LIMIT)
        assert _show(kit, screens.CLAUDE_READY_TO_RESUME) == "resume-sent"
    assert len(kit.sent) == budget

    # A sighting cannot prove a new limit, so identical prompts stay bounded.
    assert _show(kit, screens.CLAUDE_ACTIVE) == "resume-verified"
    _show(kit, screens.CLAUDE_SESSION_LIMIT)
    assert _show(kit, screens.CLAUDE_READY_TO_RESUME) == "already-actioned"
    assert len(kit.sent) == budget
    assert kit.supervisor.store.records[key].state is ActionState.VERIFIED

    # Any other reset prompt has its own budget; the session is not stuck.
    assert _show(kit, [*screens.CLAUDE_READY_TO_RESUME, "  later"]) == "resume-sent"


def test_the_same_prompt_without_a_new_limit_stays_answered(tmp_path: Path) -> None:
    """This screen carries its own limit banner, so only the record refuses it."""
    kit = harness_module.build(tmp_path, now=NOW, config=Config(mode=Mode.AUTO, policy=Policy()))
    info = kit.inspector.add_claude(PID)
    ref = kit.terminal.add(
        SESSION,
        shell_pid=100,
        foreground_pid=PID,
        screen=list(screens.CLAUDE_2_1_341_RESET_ENTER),
    )
    kit.supervisor.select(ref, info.identity, "claude", "synthetic")
    kit.quota["claude"].availability = Availability.UNKNOWN
    assert kit.supervisor.tick()[0].reason == "resume-sent"
    assert _show(kit, screens.CLAUDE_ACTIVE) == "resume-verified"

    assert _show(kit, screens.CLAUDE_2_1_341_RESET_ENTER) == "already-actioned"
    assert len(kit.sent) == 1


@pytest.mark.parametrize(
    ("state", "result"),
    [
        (ActionState.PLANNED, ""),
        (ActionState.SENT, ""),
        # An armed wait never saw the limit end, so nothing here is newer.
        (ActionState.VERIFIED, "armed-provider-wait"),
    ],
)
def test_only_a_finished_resume_can_be_repeated(
    tmp_path: Path, state: ActionState, result: str
) -> None:
    kit, ref = _claude_session(tmp_path)
    kit.supervisor.tick()
    session = kit.supervisor.sessions[ref.key()]
    key = session.pending_key
    assert _show(kit, screens.CLAUDE_ACTIVE) == "resume-verified"
    _show(kit, screens.CLAUDE_SESSION_LIMIT)
    assert session.limit_seen
    kit.supervisor.store.records[key].state = state
    kit.supervisor.store.records[key].result = result

    assert _show(kit, screens.CLAUDE_READY_TO_RESUME) == "already-actioned"
    assert len(kit.sent) == 1
