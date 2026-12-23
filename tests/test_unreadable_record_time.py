# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""An action record whose time cannot be read is damage, not old age.

Such a record may be the only evidence of an earlier keypress. Dropping it as
expired would let a restarted watcher type the same action again.
"""

import json
from pathlib import Path

import pytest

from agent_while_true.state_store import StateStore
from agent_while_true.states import ActionState


def _load(tmp_path: Path, **overrides) -> StateStore:
    record = {
        "key": "k",
        "provider": "claude",
        "session": "s",
        "process": "p",
        "state": "SENT",
        "attempts": 1,
        **overrides,
    }
    path = tmp_path / "state.json"
    path.write_text(json.dumps({"version": 1, "actions": [record]}))
    return StateStore(path).load()


@pytest.mark.parametrize("state", list(ActionState))
@pytest.mark.parametrize("written", [{"updated_at": "x"}, {"updated_at": ""}, {}])
def test_an_unreadable_time_invalidates_the_history(tmp_path: Path, state, written) -> None:
    store = _load(tmp_path, state=state.value, **written)
    assert not store.retry_state_valid
    assert store.records == {}


def test_a_later_write_keeps_the_history_refused(tmp_path: Path) -> None:
    store = _load(tmp_path, updated_at="x")
    store.plan("other", provider="claude", session="s", process="p")
    assert not StateStore(store.path).load().retry_state_valid


def test_an_old_readable_time_still_only_expires(tmp_path: Path) -> None:
    store = _load(tmp_path, updated_at="2026-01-01T00:00:00+00:00")
    assert store.retry_state_valid
    assert store.records == {}


def test_a_capacity_record_keeps_its_spent_budget(tmp_path: Path) -> None:
    # The capacity gate refuses this one record itself; it must stay visible.
    store = _load(tmp_path, key="capacity-k", updated_at="x")
    assert store.retry_state_valid
    assert store.attempts_for("capacity-k") == 1
