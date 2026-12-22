# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""One incomplete Konsole listing does not end a selection; a dead process does."""

from pathlib import Path

import pytest

from agent_while_true import cli
from agent_while_true.fsm import APPROVAL_RECHECK_SECONDS
from tests import screens
from tests.test_auto_yes import _kit, _scan
from tests.test_fsm import PID, SESSION, _claude_session


def _hide_from_listing(kit, monkeypatch) -> None:
    """What Konsole reports when one processId or Introspect call fails."""
    monkeypatch.setattr(type(kit.terminal), "_list_sessions", lambda self, **titles: [])


def test_a_live_process_keeps_its_selection_and_its_answered_box(
    tmp_path: Path, monkeypatch
) -> None:
    kit, key = _kit(tmp_path, screens.CLAUDE_APPROVAL_YES_NO)
    assert _scan(kit) == {key: "approved"}
    kit.clock.advance(APPROVAL_RECHECK_SECONDS)
    assert _scan(kit) == {key: "resent"}
    session = kit.supervisor.sessions[key]
    with monkeypatch.context() as patch:
        _hide_from_listing(kit, patch)
        kit.supervisor.prune_and_rebind()
        cli._sync_all_sessions(kit.supervisor)
    kit.supervisor.prune_and_rebind()
    cli._sync_all_sessions(kit.supervisor)

    assert kit.supervisor.sessions[key] is session
    kit.clock.advance(1)
    assert _scan(kit) == {}
    assert len(kit.sent) == 2


@pytest.mark.parametrize("reused", [False, True], ids=["exited", "pid-reused"])
def test_a_missing_tab_whose_process_is_gone_loses_its_selection(
    tmp_path: Path, monkeypatch, reused: bool
) -> None:
    kit, _ = _claude_session(tmp_path)
    kit.inspector.remove(PID)
    if reused:
        kit.inspector.add_claude(PID, start_time=999)
    _hide_from_listing(kit, monkeypatch)
    kit.supervisor.prune_and_rebind()

    assert kit.supervisor.sessions == {}
    assert SESSION in (tmp_path / "agent-while-true.log").read_text(encoding="utf-8")
