# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A damaged action history refuses every persisted action.

The persisted records are what stops a restarted watcher from pressing a key a
second time. When they cannot be read, nobody knows what was already sent, so
no action that relies on them may be sent either.
"""

import json
from pathlib import Path

import pytest

from agent_while_true import providers
from agent_while_true.policy import evaluate
from agent_while_true.quota import Availability
from tests import screens
from tests.harness import Harness, build
from tests.test_policy import NOW, QUOTA_EXHAUSTED, make_request


def _limit_menu(tmp_path: Path) -> Harness:
    """A Claude session parked on its limit menu, on whatever state is on disk."""
    kit = build(tmp_path)
    info = kit.inspector.add_claude(4101)
    ref = kit.terminal.add(
        "/Sessions/1", shell_pid=100, foreground_pid=info.pid, screen=screens.CLAUDE_LIMIT_MENU
    )
    kit.quota["claude"].availability = Availability.EXHAUSTED
    kit.supervisor.select(ref, info.identity, "claude", "synthetic")
    return kit


def test_the_ready_prompt_is_refused_without_readable_history() -> None:
    assert evaluate(make_request()).allowed
    decision = evaluate(make_request(retry_state_valid=False))
    assert not decision.allowed
    assert decision.reason == "retry-state-unreadable"


def test_the_automatic_wait_is_refused_without_readable_history() -> None:
    menu = providers.CLAUDE.recognise(screens.CLAUDE_LIMIT_MENU, now=NOW)
    request = {"recognition": menu, "quota": QUOTA_EXHAUSTED}
    assert evaluate(make_request(**request)).allowed
    decision = evaluate(make_request(**request, retry_state_valid=False))
    assert not decision.allowed
    assert decision.reason == "retry-state-unreadable"


def test_a_screen_with_nothing_to_send_keeps_its_own_reason() -> None:
    working = providers.CLAUDE.recognise(screens.CLAUDE_ACTIVE, now=NOW)
    decision = evaluate(make_request(recognition=working, retry_state_valid=False))
    assert decision.reason.startswith("no-recognised-blocking-prompt:")


@pytest.mark.parametrize("damage", ["truncated", "malformed-record", "other-version"])
def test_a_restart_on_damaged_history_never_repeats_the_keypress(tmp_path: Path, damage) -> None:
    first = _limit_menu(tmp_path)
    assert first.supervisor.tick()[0].allowed
    assert len(first.sent) == 1

    path = first.supervisor.store.path
    document = json.loads(path.read_text(encoding="utf-8"))
    if damage == "truncated":
        path.write_text(path.read_text(encoding="utf-8")[:-20], encoding="utf-8")
    elif damage == "malformed-record":
        del document["actions"][0]["state"]
        path.write_text(json.dumps(document), encoding="utf-8")
    else:
        path.write_text(json.dumps({**document, "version": 99}), encoding="utf-8")

    restarted = _limit_menu(tmp_path)
    for _ in range(3):
        assert restarted.supervisor.tick()[0].reason == "retry-state-unreadable"
        restarted.clock.advance(60)
    assert restarted.sent == []


def test_removing_the_damaged_file_restores_automation(tmp_path: Path) -> None:
    path = tmp_path / "state.json"
    path.write_text("{malformed", encoding="utf-8")
    assert _limit_menu(tmp_path).supervisor.tick()[0].reason == "retry-state-unreadable"
    path.unlink()
    assert _limit_menu(tmp_path).supervisor.tick()[0].allowed
