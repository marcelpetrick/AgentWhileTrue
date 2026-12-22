# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A record that an unsettled retry attempt still points at does not expire.

The attempt can only be verified through its record. Dropping the record by age
while keeping the episode would leave that session unsettled for good.
"""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from agent_while_true.state_store import StateStore
from agent_while_true.states import ActionState
from tests.harness import build
from tests.test_codex_retry import TONIGHTS_LIMIT, setup_codex


def _tomorrow() -> datetime:
    return datetime.now(UTC) + timedelta(hours=25)


def _store_with_attempt(tmp_path: Path) -> StateStore:
    store = StateStore.in_directory(tmp_path).load()
    episode = store.ensure_episode(
        "episode-one",
        provider="codex",
        session="org.kde.konsole-1:/Sessions/2",
        process="15102:987:pts/3",
        prompt_key="a" * 64,
        reset_at="2026-09-10T21:52:00+02:00",
        first_seen_at="2026-09-10T21:50:52+02:00",
    )
    store.plan_episode_attempt(
        episode.key, "a1", provider="codex", session=episode.session, process=episode.process
    )
    return store


@pytest.mark.parametrize("state", [ActionState.PLANNED, ActionState.SENT])
def test_the_record_of_a_pending_attempt_outlives_the_ttl(tmp_path: Path, state) -> None:
    store = _store_with_attempt(tmp_path)
    store.mark("a1", state)
    store.plan("unrelated", provider="claude", session="s", process="p")

    later = StateStore(store.path).load(now=_tomorrow())

    assert later.episodes["episode-one"].pending_key == "a1"
    assert set(later.records) == {"a1"}
    assert later.records["a1"].state is state


def test_a_settled_attempt_expires_as_before(tmp_path: Path) -> None:
    store = _store_with_attempt(tmp_path)
    store.mark("a1", ActionState.FAILED)
    store.update_episode("episode-one", pending_key="")
    later = StateStore(store.path).load(now=_tomorrow())
    assert "episode-one" in later.episodes
    assert later.records == {}


def test_a_restart_a_day_later_verifies_the_sent_attempt(tmp_path: Path) -> None:
    kit, session = setup_codex(tmp_path)
    kit.supervisor.tick()
    kit.clock.advance(180)
    assert kit.supervisor.tick()[0].allowed
    record = kit.supervisor.store.records[session.pending_key]
    record.updated_at = (datetime.now(UTC) - timedelta(hours=25)).isoformat()
    kit.supervisor.store.save()

    restarted = build(tmp_path, now=kit.clock.wall, config=kit.supervisor.config)
    info = restarted.inspector.add_codex(423301)
    ref = restarted.terminal.add(
        "/Sessions/1", shell_pid=100, foreground_pid=info.pid, screen=TONIGHTS_LIMIT
    )
    restarted.supervisor.select(ref, info.identity, "codex", "synthetic")

    assert restarted.supervisor.tick()[0].reason == "verify:still-blocked"
    assert restarted.sent == []
