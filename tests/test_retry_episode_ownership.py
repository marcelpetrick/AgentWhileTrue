# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A timed-retry episode settles its own attempts and governs nothing else.

An attempt belongs to the episode that reserved it, whatever banner is on screen
when the result is read. A menu or an Enter prompt that follows a limit composer
is a different action with its own budget and its own proof of success.
"""

from datetime import timedelta
from pathlib import Path

import pytest

from agent_while_true.config import Config, Mode, Policy
from agent_while_true.quota import Availability
from agent_while_true.states import ActionState, SessionState
from tests import screens
from tests.harness import build
from tests.test_claude_timed_resume import GLYPH, RESET, SCREEN, WORKING, _setup, _until
from tests.test_codex_retry import COMPOSER, FIRST, TONIGHTS_LIMIT, setup_codex

TAB = "/Sessions/1"
OTHER_LIMIT = ["▌ You've hit your usage limit. Try again at 11:40 PM.", "", COMPOSER]
CODEX_WORKING = ["• Working", "", COMPOSER]
READY = ["● Usage limit has reset · press enter to continue", "", f"{GLYPH} "]
MENU_KEYS = "\x1b[B\r"


def _tick(kit, seconds: float = 0):
    kit.clock.advance(seconds)
    return kit.supervisor.tick()[0]


def _log(tmp_path: Path) -> str:
    return (tmp_path / "agent-while-true.log").read_text()


def _sent_codex(tmp_path: Path):
    kit, session = setup_codex(tmp_path)
    kit.supervisor.tick()
    assert _tick(kit, 68 + FIRST).reason == "resume-sent"
    return kit, session, session.retry_episode_key


def _three_blocked_trials(kit) -> None:
    kit.supervisor.tick()
    _until(kit, RESET + timedelta(seconds=60))
    assert _tick(kit, 1).reason == "verify:still-blocked"
    for delay in (120, 300):
        assert _tick(kit, delay).reason == "resume-sent"
        assert _tick(kit, 1).reason == "verify:still-blocked"


# -- settling --------------------------------------------------------------


def test_another_banner_as_the_answer_settles_the_attempt_that_was_sent(tmp_path: Path) -> None:
    kit, session, old = _sent_codex(tmp_path)
    kit.terminal.set_screen(TAB, OTHER_LIMIT)
    assert _tick(kit, 1).reason == "verify:still-blocked"

    episode = kit.supervisor.store.get_episode(old)
    assert (episode.pending_key, episode.attempts, episode.completed) == ("", 1, False)
    verdict = next(line for line in _log(tmp_path).splitlines() if "resume_not_verified" in line)
    assert f"episode={old} " in verdict
    assert " attempt=1/11 " in verdict
    kit.supervisor.tick()
    assert session.retry_episode_key not in {"", old}

    kit.terminal.set_screen(TAB, TONIGHTS_LIMIT)
    assert _tick(kit, 60).reason == "waiting-for-reset"
    assert session.retry_episode_key == old
    assert len(kit.sent) == 1


def test_work_after_another_banner_settles_the_attempt_that_was_sent(tmp_path: Path) -> None:
    """The first working redraw may still show a banner with another clock."""
    kit, session, old = _sent_codex(tmp_path)
    kit.terminal.set_screen(TAB, CODEX_WORKING)
    assert _tick(kit, 1).reason == "verifying"
    session.retry_episode_key = ""  # what anchoring another banner leaves
    assert _tick(kit, 3).reason == "resume-verified"

    episode = kit.supervisor.store.get_episode(old)
    assert (episode.pending_key, episode.completed) == ("", True)


@pytest.mark.parametrize("state", [ActionState.FAILED, ActionState.VERIFIED])
def test_a_settled_attempt_is_released_after_a_restart(tmp_path: Path, state: ActionState) -> None:
    """Settling is two writes; a stop between them leaves a known outcome."""
    kit, session, key = _sent_codex(tmp_path)
    kit.supervisor.store.mark(session.pending_key, state)

    again = build(tmp_path, now=kit.clock.wall, config=kit.supervisor.config)
    info = again.inspector.add_codex(423301)
    ref = again.terminal.add(TAB, shell_pid=100, foreground_pid=info.pid, screen=TONIGHTS_LIMIT)
    again.supervisor.select(ref, info.identity, "codex", "synthetic")
    again.quota["codex"].availability = Availability.UNKNOWN
    assert _tick(again).reason == "waiting-for-reset"

    episode = again.supervisor.store.get_episode(key)
    assert (episode.pending_key, episode.attempts) == ("", 1)
    assert again.sent == []
    assert _tick(again, again.supervisor.config.retry_schedule[1]).reason == "resume-sent"


def test_an_observer_never_releases_another_watchers_attempt(tmp_path: Path) -> None:
    kit, session, key = _sent_codex(tmp_path)
    kit.supervisor.store.mark(session.pending_key, ActionState.FAILED)
    pending = session.pending_key
    saved = kit.supervisor.store.path.read_text()

    config = Config(mode=Mode.OBSERVE, policy=Policy(allow_codex_auto_resume=True))
    again = build(tmp_path, now=kit.clock.wall, config=config)
    info = again.inspector.add_codex(423301)
    ref = again.terminal.add(TAB, shell_pid=100, foreground_pid=info.pid, screen=TONIGHTS_LIMIT)
    again.supervisor.select(ref, info.identity, "codex", "synthetic")
    again.supervisor.sessions[ref.key()].retry_episode_key = key
    again.supervisor.tick()

    assert again.supervisor.store.get_episode(key).pending_key == pending
    assert kit.supervisor.store.path.read_text() == saved


@pytest.mark.parametrize("damaged", [False, True])
def test_work_after_the_episode_left_the_store_ends_quietly(tmp_path: Path, damaged: bool) -> None:
    """Regaining control reloads the file, which may no longer hold the episode."""
    kit, session = setup_codex(tmp_path)
    kit.supervisor.tick()
    assert session.retry_episode_key
    if damaged:
        kit.supervisor.store.path.write_text("{")
        kit.supervisor.store.load()
    else:
        kit.supervisor.store.episodes.clear()
    kit.terminal.set_screen(TAB, CODEX_WORKING)
    _tick(kit, 2)
    _tick(kit, 4)

    assert session.retry_episode_key == ""
    assert session.reset_first_seen is None
    assert kit.supervisor.store.episodes == {}


# -- attempt budgets -------------------------------------------------------


def test_a_failed_trial_is_logged_as_the_attempt_it_spent(tmp_path: Path) -> None:
    kit, session = _setup(tmp_path)
    kit.supervisor.tick()
    kit.terminal.send_fails = True
    _until(kit, RESET + timedelta(seconds=60))

    failed = next(line for line in _log(tmp_path).splitlines() if "resume_send_failed" in line)
    assert " attempt=1/11 " in failed
    assert session.attempts_since_success == 0


def test_confirmed_work_returns_the_attempts_of_the_limit_it_ended(tmp_path: Path) -> None:
    kit, session = _setup(tmp_path)
    _three_blocked_trials(kit)
    kit.terminal.set_screen(TAB, WORKING)
    _tick(kit, 4)
    _tick(kit, 4)
    assert (session.pending_key, session.attempts_since_success) == ("", 0)

    kit.terminal.set_screen(TAB, screens.CLAUDE_LIMIT_MENU)
    assert _tick(kit).reason == "resume-sent"
    assert kit.sent[-1] == (TAB, MENU_KEYS)


def test_failed_enters_are_forgiven_only_by_confirmed_work(tmp_path: Path) -> None:
    kit, session = _setup(tmp_path)
    kit.quota["claude"].availability = Availability.AVAILABLE
    kit.quota["claude"].observed_at = RESET + timedelta(hours=1)
    kit.terminal.set_screen(TAB, screens.CLAUDE_LIMIT_MENU)
    kit.terminal.send_fails = True
    assert _tick(kit).reason == "send-failed"
    assert session.attempts_since_success == 1
    kit.terminal.send_fails = False

    kit.terminal.set_screen(TAB, WORKING)
    _tick(kit, 1)
    assert session.attempts_since_success == 1  # one redraw proves nothing
    _tick(kit, 3)
    assert session.attempts_since_success == 0


def test_confirmed_work_keeps_an_unsettled_action_in_flight(tmp_path: Path) -> None:
    kit, session = _setup(tmp_path)
    kit.supervisor.tick()
    record = kit.supervisor.store.plan(
        "planned", provider="claude", session=session.ref.key(), process=session.describe_process()
    )
    session.pending_key = record.key
    kit.terminal.set_screen(TAB, WORKING)
    _tick(kit, 1)
    _tick(kit, 3)

    assert session.retry_episode_key == ""
    assert session.pending_key == record.key
    assert kit.supervisor.action_in_flight(session)


# -- what an episode governs -----------------------------------------------


@pytest.mark.parametrize("mode", [Mode.AUTO, Mode.ASK])
def test_a_menu_with_another_reset_does_not_move_the_composers(tmp_path: Path, mode: Mode) -> None:
    kit, session = _setup(tmp_path, mode=mode)
    kit.supervisor.tick()
    assert session.reset_at == RESET
    # This menu prints 3:20am, the composer 8:10pm.
    kit.terminal.set_screen(TAB, screens.CLAUDE_LIMIT_MENU)
    _tick(kit, 1)
    kit.terminal.set_screen(TAB, SCREEN)
    _tick(kit, 6)
    _tick(kit, 1)
    assert session.reset_at == RESET


def test_an_enter_prompt_is_answered_without_ending_the_timed_retry(tmp_path: Path) -> None:
    """One working screen proves the Enter; the retry still wants its two."""
    kit, session = _setup(tmp_path)
    kit.supervisor.tick()
    key = session.retry_episode_key
    kit.terminal.set_screen(TAB, READY)
    assert _tick(kit, 2).reason == "resume-sent"
    assert kit.sent == [(TAB, "\r")]
    kit.terminal.set_screen(TAB, WORKING)
    assert _tick(kit, 5).reason == "resume-verified"
    assert not kit.supervisor.store.get_episode(key).completed
    _tick(kit, 1)
    _tick(kit, 3)
    assert kit.supervisor.store.get_episode(key).completed


def test_a_spent_attempt_without_a_saved_deadline_does_not_wait(tmp_path: Path) -> None:
    kit, session = _setup(tmp_path)
    _three_blocked_trials(kit)
    kit.supervisor.store.update_episode(session.retry_episode_key, next_retry_at="")
    session.next_check_at = None
    assert _tick(kit, 1).reason == "resume-sent"


def test_the_wait_menu_is_armed_while_a_timed_retry_is_waiting(tmp_path: Path) -> None:
    kit, session = _setup(tmp_path)
    kit.supervisor.tick()
    key = session.retry_episode_key
    before = kit.supervisor.store.get_episode(key)
    kit.terminal.set_screen(TAB, screens.CLAUDE_LIMIT_MENU)
    assert _tick(kit, 2).reason == "resume-sent"
    assert kit.sent == [(TAB, MENU_KEYS)]

    kit.terminal.set_screen(TAB, screens.CLAUDE_CONTINUING_SHORTLY)
    assert _tick(kit, 5).reason == "verify:armed-provider-wait"
    assert session.state is SessionState.WAITING_FOR_RESET
    assert kit.supervisor.activity.waits_armed == 1
    # Claude waits now; nothing has resumed, so the retry is neither spent nor over.
    assert kit.supervisor.store.get_episode(key) == before
    assert session.retry_episode_key == key

    kit.terminal.set_screen(TAB, WORKING)
    _tick(kit, 4)
    assert not kit.supervisor.store.get_episode(key).completed
    _tick(kit, 4)
    assert kit.supervisor.store.get_episode(key).completed


def test_the_wait_menu_is_armed_after_the_timed_retries_are_spent(tmp_path: Path) -> None:
    """The trials have a budget of their own; they leave the menu's untouched."""
    kit, session = _setup(tmp_path)
    kit.supervisor.tick()
    _until(kit, RESET + timedelta(seconds=60))
    _tick(kit, 1)
    for delay in kit.supervisor.config.retry_schedule[1:]:
        assert _tick(kit, delay).reason == "resume-sent"
        _tick(kit, 1)
    assert _tick(kit, 1).reason == "retry-budget-exhausted"
    trials = len(kit.sent)

    kit.terminal.set_screen(TAB, screens.CLAUDE_LIMIT_MENU)
    assert _tick(kit, 1).reason == "resume-sent"
    assert kit.sent[trials:] == [(TAB, MENU_KEYS)]
    assert kit.supervisor.store.get_episode(session.retry_episode_key).exhausted


def test_a_menu_that_did_not_arm_backs_off_without_moving_the_timed_retry(
    tmp_path: Path,
) -> None:
    kit, session = _setup(tmp_path)
    kit.supervisor.tick()
    before = kit.supervisor.store.get_episode(session.retry_episode_key)
    kit.terminal.set_screen(TAB, screens.CLAUDE_LIMIT_MENU)
    assert _tick(kit, 2).reason == "resume-sent"
    assert _tick(kit, 5).reason == "verify:still-blocked"
    assert kit.supervisor.store.get_episode(before.key) == before
    first, second, *_ = kit.supervisor.config.retry_delays
    assert _tick(kit, min(first, second) - 1).reason == "waiting-for-reset"
    assert len(kit.sent) == 1

    for _ in range(8):
        _tick(kit, 61)
    assert len(kit.sent) == kit.supervisor.config.max_resume_attempts
    assert session.last_reason == "max-resume-attempts-reached"


def test_an_unsettled_trial_still_blocks_the_wait_menu(tmp_path: Path) -> None:
    """The typed text may yet arrive; nothing else may be pressed before that."""
    kit, session = _setup(tmp_path)
    kit.supervisor.tick()
    key = session.retry_episode_key
    kit.supervisor.store.plan_episode_attempt(
        key,
        f"{key}-1",
        provider="claude",
        session=session.ref.key(),
        process=session.describe_process(),
    )
    kit.terminal.set_screen(TAB, screens.CLAUDE_LIMIT_MENU)
    assert _tick(kit, 2).reason == "retry-attempt-unsettled"
    assert kit.sent == []


def test_a_trial_answered_by_an_armed_wait_is_not_a_recovery(tmp_path: Path) -> None:
    kit, session = _setup(tmp_path)
    kit.supervisor.tick()
    _until(kit, RESET + timedelta(seconds=60))
    kit.terminal.set_screen(TAB, screens.CLAUDE_CONTINUING_SHORTLY)
    assert _tick(kit, 1).reason == "verify:still-blocked"

    episode = kit.supervisor.store.get_episode(session.retry_episode_key)
    assert (episode.completed, episode.attempts, episode.pending_key) == (False, 1, "")
    assert kit.supervisor.activity.waits_armed == 0


def test_an_identical_limit_after_an_armed_wait_keeps_its_spent_attempts(tmp_path: Path) -> None:
    kit, session = _setup(tmp_path)
    _three_blocked_trials(kit)
    key = session.retry_episode_key
    kit.terminal.set_screen(TAB, screens.CLAUDE_LIMIT_MENU)
    assert _tick(kit, 1).reason == "resume-sent"
    kit.terminal.set_screen(TAB, screens.CLAUDE_CONTINUING_SHORTLY)
    assert _tick(kit, 5).reason == "verify:armed-provider-wait"

    kit.terminal.set_screen(TAB, SCREEN)
    assert _tick(kit, 1).reason == "waiting-for-reset"
    assert session.retry_episode_key == key
    assert kit.supervisor.store.get_episode(key).attempts == 3
    assert session.reset_at == RESET
