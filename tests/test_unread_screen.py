# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A screen that was not read is no evidence: not of work, not of a closed prompt.

Konsole answers a failed read with an error, and a screen without any text says
just as little. Neither may re-arm an answered prompt, verify a continuation or
pass the hibernate key's menu check.
"""

from pathlib import Path

import pytest

from agent_while_true.fsm import APPROVAL_RECHECK_SECONDS, KEEP_MODEL_KEYSTROKES
from agent_while_true.states import ActionState, SessionState
from agent_while_true.terminal.base import SessionRef, TerminalUnavailableError
from agent_while_true.terminal.konsole import KonsoleAdapter
from tests import screens
from tests.test_auto_yes import _kit as approval_kit
from tests.test_auto_yes import _scan
from tests.test_codex_keep_model import _kit as dialog_kit
from tests.test_codex_retry import FIRST, setup_codex
from tests.test_fsm import SESSION, _claude_session
from tests.test_hibernate import _kit as hibernate_kit
from tests.test_whip_delivery import _kit as whip_kit
from tests.test_whip_delivery import _messages


def _raises(ref, lines=40):
    raise TerminalUnavailableError("read failed")


#: Every way a read can yield nothing: an error, no rows, or only blank rows.
UNREAD = pytest.mark.parametrize(
    "read",
    [_raises, lambda ref, lines=40: [], lambda ref, lines=40: ["", "   "]],
    ids=["error", "no-rows", "blank-rows"],
)


def test_a_failed_konsole_read_raises_instead_of_looking_blank() -> None:
    class Failing(KonsoleAdapter):
        def _call(self, *args: str) -> str | None:
            return None

    adapter = Failing(qdbus="/usr/bin/qdbus6")
    with pytest.raises(TerminalUnavailableError):
        adapter.read_visible_text(SessionRef("konsole", "org.kde.konsole-1", SESSION))


@UNREAD
def test_an_unread_screen_does_not_rearm_an_answered_box(tmp_path: Path, read) -> None:
    kit, key = approval_kit(tmp_path, screens.CLAUDE_APPROVAL_YES_NO)
    assert _scan(kit) == {key: "approved"}
    original = kit.terminal.read_visible_text
    kit.terminal.read_visible_text = read
    assert _scan(kit) == {}
    assert kit.supervisor.sessions[key].last_reason == "screen-unreadable"
    kit.terminal.read_visible_text = original

    assert _scan(kit) == {}
    assert len(kit.sent) == 1


@UNREAD
def test_an_unread_screen_does_not_rearm_the_model_dialog(tmp_path: Path, read) -> None:
    kit, _ = dialog_kit(tmp_path)
    kit.supervisor.tick()
    original = kit.terminal.read_visible_text
    kit.terminal.read_visible_text = read
    kit.supervisor.tick()
    kit.terminal.read_visible_text = original
    kit.clock.advance(APPROVAL_RECHECK_SECONDS)

    assert kit.supervisor.tick()[0].reason == "keep-model-unanswered"
    kit.terminal.read_visible_text = read
    kit.supervisor.tick()
    kit.terminal.read_visible_text = original
    assert kit.supervisor.tick()[0].reason == "keep-model-unanswered"
    assert [text for _, text in kit.sent] == [KEEP_MODEL_KEYSTROKES]
    log = (tmp_path / "agent-while-true.log").read_text(encoding="utf-8")
    assert log.count("reason=keep-model-unanswered") == 1


@UNREAD
def test_an_unread_screen_never_verifies_a_continuation(tmp_path: Path, read) -> None:
    kit, ref = _claude_session(tmp_path)
    session = kit.supervisor.sessions[ref.key()]
    kit.supervisor.tick()
    original = kit.terminal.read_visible_text
    kit.terminal.read_visible_text = read
    kit.clock.advance(10)

    decision = kit.supervisor.tick()[0]

    assert (decision.allowed, decision.reason) == (False, "verifying")
    assert decision.retry_at == session.verify_after
    assert session.state is SessionState.VERIFYING
    record = kit.supervisor.store.records[session.pending_key]
    assert record.state is ActionState.SENT
    assert session.limit_seen
    assert kit.supervisor.activity.budget_restarts == 0

    kit.terminal.read_visible_text = original
    kit.terminal.set_screen(SESSION, list(screens.CLAUDE_ACTIVE))
    kit.clock.advance(10)
    assert kit.supervisor.tick()[0].reason == "resume-verified"
    assert len(kit.sent) == 1


@UNREAD
def test_an_unread_screen_leaves_a_timed_retry_pending(tmp_path: Path, read) -> None:
    kit, session = setup_codex(tmp_path)
    kit.supervisor.tick()
    kit.clock.advance(68 + FIRST)
    assert kit.supervisor.tick()[0].allowed
    kit.terminal.read_visible_text = read
    kit.clock.advance(1)

    assert kit.supervisor.tick()[0].reason == "verifying"
    episode = kit.supervisor.store.get_episode(session.retry_episode_key)
    assert episode.pending_key == session.pending_key
    assert not episode.completed


def test_an_unread_screen_keeps_the_backoff_of_an_unverified_continuation(tmp_path: Path) -> None:
    """Forgetting the deadline would press Enter again on the next good read."""
    kit, ref = _claude_session(tmp_path)
    session = kit.supervisor.sessions[ref.key()]
    kit.supervisor.tick()
    kit.clock.advance(5)
    assert kit.supervisor.tick()[0].reason == "verify:still-blocked"
    due = session.next_check_at
    kit.terminal.set_screen(SESSION, [])
    kit.clock.advance(1)
    assert kit.supervisor.tick()[0].reason == "screen-unreadable"
    kit.terminal.set_screen(SESSION, list(screens.CLAUDE_READY_TO_RESUME))
    kit.clock.advance(1)

    assert kit.supervisor.tick()[0].reason == "waiting-for-reset"
    assert session.next_check_at == due
    assert len(kit.sent) == 1


@UNREAD
@pytest.mark.parametrize("good_reads", [0, 1])
def test_hibernate_refuses_a_menu_it_could_not_read(tmp_path: Path, read, good_reads: int) -> None:
    kit, claude, codex = hibernate_kit(tmp_path, codex=screens.CODEX_0_167_KEEP_MODEL_DIALOG)
    original = kit.terminal.read_visible_text
    seen = {"n": 0}

    def flaky(ref, lines=40):
        if ref.session_id != "/Sessions/2":
            return original(ref, lines)
        seen["n"] += 1
        return original(ref, lines) if seen["n"] <= good_reads else read(ref, lines)

    kit.terminal.read_visible_text = flaky

    assert kit.supervisor.hibernate() == {claude: "delivered", codex: "screen-unreadable"}
    assert [session for session, _ in kit.sent] == [SESSION]


def test_a_reminder_waits_for_a_screen_that_can_be_read(tmp_path: Path) -> None:
    kit, claude, _ = whip_kit(tmp_path)
    original = kit.terminal.read_visible_text
    kit.terminal.read_visible_text = _raises
    assert kit.supervisor.whip(_messages())[claude].reason == "queued:screen-unreadable"
    assert kit.sent == []

    kit.terminal.read_visible_text = original
    assert kit.supervisor.deliver_queued_whips()[claude].delivered


@pytest.mark.parametrize("read_number", [2, 3], ids=["revalidation", "final-recheck"])
def test_an_unread_screen_before_the_keypress_cancels_it(tmp_path: Path, read_number: int) -> None:
    kit, _ = _claude_session(tmp_path)
    original = kit.terminal.read_visible_text
    seen = {"n": 0}

    def flaky(ref, lines=40):
        seen["n"] += 1
        return [] if seen["n"] == read_number else original(ref, lines)

    kit.terminal.read_visible_text = flaky

    assert kit.supervisor.tick()[0].reason == "revalidation-failed:screen-unreadable"
    assert kit.sent == []


def test_an_approval_that_cannot_be_reread_is_refused(tmp_path: Path) -> None:
    kit, key = approval_kit(tmp_path, screens.CLAUDE_APPROVAL_YES_NO)
    kit.supervisor.tick()
    kit.terminal.read_visible_text = _raises

    assert kit.supervisor.approve_pending() == {key: "screen-unreadable"}
    assert kit.sent == []
