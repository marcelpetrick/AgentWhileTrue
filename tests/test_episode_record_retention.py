# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A finished retry episode and the records of its attempts age out together.

A record outliving its episode collides with the first attempt of the same
limit returning; an episode dropped before its records are old would hand that
limit a fresh budget.
"""

from datetime import datetime, timedelta
from pathlib import Path

import pytest

from agent_while_true import state_store
from agent_while_true.state_store import StateStore
from agent_while_true.states import ActionState
from tests.test_codex_retry import COMPOSER, TONIGHTS_LIMIT, setup_codex

RESET = datetime.fromisoformat("2026-09-10T21:52:00+02:00")
EPISODE = "episode"
WHO = {"provider": "codex", "session": "s", "process": "p"}


def _ensure(store: StateStore, key: str = EPISODE) -> None:
    store.ensure_episode(
        key,
        **WHO,
        prompt_key="a" * 64,
        reset_at=RESET.isoformat(),
        first_seen_at=RESET.isoformat(),
    )


def _finished(
    tmp_path: Path, *, after: timedelta, state: ActionState = ActionState.VERIFIED
) -> StateStore:
    """One completed episode whose only attempt was last touched ``after`` its reset."""
    store = StateStore.in_directory(tmp_path)
    _ensure(store)
    store.plan_episode_attempt(EPISODE, f"{EPISODE}-1", **WHO)
    record = store.mark(f"{EPISODE}-1", state)
    assert record is not None
    record.updated_at = (RESET + after).isoformat()
    store.update_episode(EPISODE, completed=True, pending_key="")
    return store


def _clean(store: StateStore, how: str, now: datetime) -> StateStore:
    if how == "load":
        return StateStore(store.path).load(now=now)
    store.prune_episodes(now=now)
    return store


@pytest.mark.parametrize("how", ["load", "prune"])
@pytest.mark.parametrize(
    "state", [ActionState.PLANNED, ActionState.SENT, ActionState.VERIFIED, ActionState.FAILED]
)
def test_the_records_go_with_their_episode(tmp_path: Path, how: str, state) -> None:
    store = _finished(tmp_path, after=timedelta(minutes=1), state=state)
    store = _clean(store, how, RESET + timedelta(hours=25))
    assert store.episodes == {}
    assert store.records == {}
    # The same limit showing again can be planned instead of raising.
    _ensure(store)
    planned, _ = store.plan_episode_attempt(EPISODE, f"{EPISODE}-1", **WHO)
    assert planned.attempts == 1


def test_pruned_records_leave_the_file_too(tmp_path: Path) -> None:
    store = _finished(tmp_path, after=timedelta(minutes=1))
    store.prune_episodes(now=RESET + timedelta(hours=25))
    assert f"{EPISODE}-1" not in store.path.read_text()


@pytest.mark.parametrize("how", ["load", "prune"])
def test_a_recent_attempt_keeps_the_spent_budget(tmp_path: Path, how: str) -> None:
    """A limit resumed long after its reset must not regain attempts minutes later."""
    store = _finished(tmp_path, after=timedelta(hours=30))
    kept = _clean(store, how, RESET + timedelta(hours=31))
    assert kept.episodes[EPISODE].attempts == 1
    assert set(kept.records) == {f"{EPISODE}-1"}
    gone = _clean(kept, how, RESET + timedelta(hours=55))
    assert (gone.episodes, gone.records) == ({}, {})


def test_pruning_leaves_every_other_record_alone(tmp_path: Path) -> None:
    store = _finished(tmp_path, after=timedelta(minutes=1))
    _ensure(store, "open")
    others = {f"{EPISODE}-x", "unrelated", "capacity-1", f"{EPISODE}-2"}
    for key in others:
        store.plan(key, **WHO).updated_at = RESET.isoformat()
    # Another episode still waits for this one, whatever its name says.
    store.update_episode("open", pending_key=f"{EPISODE}-2")
    store.prune_episodes(now=RESET + timedelta(hours=25))
    assert set(store.episodes) == {"open"}
    assert set(store.records) == others


def test_a_limit_returning_after_a_late_resume_spends_the_same_budget(
    tmp_path: Path, monkeypatch
) -> None:
    kit, session = setup_codex(tmp_path)
    monkeypatch.setattr(state_store, "_now_text", lambda: kit.clock.now().isoformat())
    kit.supervisor.tick()
    episode = session.retry_episode_key
    # The computer slept past the reset for more than a day.
    kit.clock.advance(timedelta(hours=30).total_seconds())
    while not kit.sent:
        kit.supervisor.tick()
        kit.clock.advance(1)
    kit.terminal.set_screen("/Sessions/1", ["• Working (1s · esc to interrupt)", "", COMPOSER])
    for _ in range(3):
        kit.supervisor.tick()
        kit.clock.advance(3)
    assert kit.supervisor.store.episodes[episode].completed

    kit.supervisor.prune_and_rebind()
    kit.terminal.set_screen("/Sessions/1", TONIGHTS_LIMIT)
    kit.supervisor.tick()
    assert session.retry_episode_key == episode
    assert kit.supervisor.store.episodes[episode].attempts == 1
    kit.clock.advance(kit.supervisor.config.retry_schedule[1])
    kit.supervisor.tick()
    assert len(kit.sent) == 2
    assert kit.supervisor.store.episodes[episode].attempts == 2
