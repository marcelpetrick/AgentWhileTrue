# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Every sent action gets settled, and no memory of a limit outlives that limit.

A clock jump, a mode switch or one failed process read must not leave a sent
continuation in flight for good, and confirmed work ends the reset anchor and
the capacity timer that belonged to the earlier interruption.
"""

from dataclasses import replace
from pathlib import Path

import pytest

from agent_while_true.config import Config, Mode, Policy
from agent_while_true.states import ActionState, SessionState
from tests import screens
from tests.test_capacity_retry import WORKING, advance, setup_capacity
from tests.test_codex_retry import (
    COMPOSER,
    FIRST,
    TONIGHTS_LIMIT,
    _complete_retry_with_stable_activity,
    setup_codex,
)
from tests.test_fsm import PID, SESSION, _claude_session

RESUME = Policy(allow_codex_auto_resume=True)


def _sent_codex_retry(tmp_path: Path):
    config = Config(mode=Mode.AUTO, policy=RESUME, retry_schedule=(1, 2))
    kit, session = setup_codex(tmp_path, config=config)
    kit.supervisor.tick()
    kit.clock.advance(68 + FIRST)
    assert kit.supervisor.tick()[0].allowed
    return kit, session


@pytest.mark.parametrize("mode", [Mode.OBSERVE, Mode.ASK])
def test_confirmed_work_ends_the_anchor_of_an_unanswered_limit(tmp_path: Path, mode: Mode) -> None:
    """Tomorrow's bare clock must not be dated from a limit that is long over."""
    kit, session = setup_codex(tmp_path, config=Config(mode=mode, policy=RESUME))
    kit.supervisor.tick()
    assert session.reset_first_seen is not None
    kit.terminal.set_screen(SESSION, ["• Working", "", COMPOSER])
    kit.clock.advance(5)
    kit.supervisor.tick()
    assert session.reset_first_seen is not None  # one redraw proves nothing
    kit.clock.advance(5)
    kit.supervisor.tick()
    assert session.reset_first_seen is None

    kit.clock.advance(23 * 3600 - 10)
    kit.terminal.set_screen(SESSION, TONIGHTS_LIMIT)
    kit.supervisor.config = replace(kit.supervisor.config, mode=Mode.AUTO)
    assert not kit.supervisor.tick()[0].allowed
    assert kit.sent == []
    assert session.reset_at > kit.clock.wall


def test_one_failed_process_read_does_not_block_a_timed_retry(tmp_path: Path) -> None:
    kit, session = _sent_codex_retry(tmp_path)
    kit.terminal.set_foreground(SESSION, 0)
    kit.clock.advance(1)
    assert kit.supervisor.tick()[0].reason == "verify:process-gone"
    episode = kit.supervisor.store.get_episode(session.retry_episode_key)
    assert (episode.pending_key, episode.attempts) == ("", 1)

    kit.terminal.set_foreground(SESSION, 423301)
    kit.clock.advance(60)
    assert kit.supervisor.tick()[0].reason == "resume-sent"
    assert len(kit.sent) == 2


def test_one_failed_process_read_does_not_repeat_an_enter_at_once(tmp_path: Path) -> None:
    kit, _ = _claude_session(tmp_path)
    kit.supervisor.tick()
    kit.terminal.set_foreground(SESSION, 0)
    kit.clock.advance(5)
    assert kit.supervisor.tick()[0].reason == "verify:process-gone"
    kit.terminal.set_foreground(SESSION, PID)
    kit.clock.advance(1)

    assert kit.supervisor.tick()[0].reason == "waiting-for-reset"
    assert len(kit.sent) == 1


def test_a_clock_jump_still_verifies_a_sent_enter(tmp_path: Path) -> None:
    kit, ref = _claude_session(tmp_path)
    kit.supervisor.tick()
    kit.terminal.set_screen(SESSION, list(screens.CLAUDE_APPROVAL_YES_NO))
    kit.clock.suspend(3600)

    assert kit.supervisor.tick()[0].reason == "resume-verified"
    assert kit.supervisor.approve_pending() == {ref.key(): "approved"}


def test_an_observe_period_still_verifies_a_sent_enter_afterwards(tmp_path: Path) -> None:
    kit, ref = _claude_session(tmp_path)
    session = kit.supervisor.sessions[ref.key()]
    kit.supervisor.tick()
    kit.supervisor.config = replace(kit.supervisor.config, mode=Mode.OBSERVE)
    for _ in range(2):
        kit.clock.advance(10)
        assert not kit.supervisor.tick()[0].allowed
    record = kit.supervisor.store.records[session.pending_key]
    assert record.state is ActionState.SENT
    assert kit.supervisor.action_in_flight(session)

    kit.supervisor.config = replace(kit.supervisor.config, mode=Mode.AUTO)
    kit.terminal.set_screen(SESSION, list(screens.CLAUDE_ACTIVE))
    kit.clock.advance(2)
    assert kit.supervisor.tick()[0].reason == "resume-verified"
    assert not kit.supervisor.action_in_flight(session)
    assert session.state is SessionState.ACTIVE


def test_ask_mode_settles_the_episode_it_verifies(tmp_path: Path) -> None:
    kit, session = _sent_codex_retry(tmp_path)
    key = session.retry_episode_key
    kit.supervisor.config = replace(kit.supervisor.config, mode=Mode.ASK)
    _complete_retry_with_stable_activity(kit, session)

    episode = kit.supervisor.store.get_episode(key)
    assert (episode.pending_key, episode.completed) == ("", True)


def test_a_later_capacity_error_gets_its_own_initial_wait(tmp_path: Path, monkeypatch) -> None:
    kit, session = setup_capacity(tmp_path, monkeypatch)
    kit.supervisor.tick()
    kit.terminal.set_screen(SESSION, [])
    advance(kit, 1)
    assert session.capacity_first_seen is not None  # nothing was read
    kit.terminal.set_screen(SESSION, WORKING)
    advance(kit, 1)
    kit.terminal.set_screen(SESSION, screens.CODEX_MODEL_CAPACITY)

    assert advance(kit, 600).reason == "capacity-retry-not-due"
    assert kit.sent == []
    assert advance(kit, 5).allowed
