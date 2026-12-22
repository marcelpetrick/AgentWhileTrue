# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A failed ``sendText`` may still have typed: the key counts as delivered.

qdbus can time out after Konsole already accepted the call. The attempt is
spent, the answered prompt is remembered, and nothing presses that prompt again.
"""

from pathlib import Path

import pytest

from agent_while_true.config import Config
from agent_while_true.fsm import APPROVAL_RECHECK_SECONDS, KEEP_MODEL_KEYSTROKES
from agent_while_true.states import ActionState
from agent_while_true.terminal.base import TerminalUnavailableError
from tests import harness, screens
from tests.test_auto_yes import _kit as approval_kit
from tests.test_auto_yes import _scan
from tests.test_codex_keep_model import _kit as dialog_kit
from tests.test_codex_keep_model import _log
from tests.test_fsm import SESSION, _claude_session

FAILED = "send-failed:TerminalUnavailableError"


def _deliver_but_time_out(kit) -> None:
    """The key lands in the terminal; only its acknowledgement is lost."""

    def send_text(ref, text):
        kit.terminal.sent.append((ref.session_id, text))
        raise TerminalUnavailableError("sendText timed out")

    kit.terminal.send_text = send_text


def _codex_approval_kit(tmp_path: Path):
    kit = harness.build(tmp_path)
    info = kit.inspector.add_codex(4202)
    ref = kit.terminal.add(
        SESSION, shell_pid=200, foreground_pid=4202, screen=screens.CODEX_APPROVAL_EXEC_0_173_0
    )
    kit.supervisor.select(ref, info.identity, "codex", "web : codex")
    return kit, ref.key()


def _claude_approval_kit(tmp_path: Path):
    return approval_kit(tmp_path, screens.CLAUDE_APPROVAL_YES_NO)


@pytest.mark.parametrize("build", [_claude_approval_kit, _codex_approval_kit])
def test_an_approval_that_timed_out_is_reported_once_and_never_resent(
    tmp_path: Path, build
) -> None:
    kit, key = build(tmp_path)
    _deliver_but_time_out(kit)

    assert _scan(kit) == {key: FAILED}
    for _ in range(4):
        kit.clock.advance(APPROVAL_RECHECK_SECONDS)
        assert _scan(kit) == {}

    session = kit.supervisor.sessions[key]
    assert kit.supervisor.approve(key, session.approval_fingerprint) == "already-approved"
    assert len(kit.sent) == 1
    assert kit.supervisor.activity.approvals == 0
    kit.supervisor.report_approval_status(auto_yes=True, paused=False, input_control=True)
    assert session.approval_status == "unanswered-manual-required"
    assert _log(tmp_path).count(f"reason={FAILED}") == 1
    assert "reason=unanswered" not in _log(tmp_path).replace("reason=unanswered-manual", "")


def test_a_resend_that_timed_out_is_the_last_one(tmp_path: Path) -> None:
    kit, key = _claude_approval_kit(tmp_path)
    assert _scan(kit) == {key: "approved"}
    _deliver_but_time_out(kit)
    kit.clock.advance(APPROVAL_RECHECK_SECONDS)
    assert _scan(kit) == {key: FAILED}
    for _ in range(3):
        kit.clock.advance(APPROVAL_RECHECK_SECONDS)
        assert _scan(kit) == {}
    assert len(kit.sent) == 2


def test_a_box_that_left_after_a_timeout_is_a_new_appearance(tmp_path: Path) -> None:
    kit, key = _claude_approval_kit(tmp_path)
    kit.terminal.send_fails = True
    assert _scan(kit) == {key: FAILED}
    kit.terminal.send_fails = False
    kit.terminal.set_screen(SESSION, list(screens.CLAUDE_IDLE_COMPOSER))
    assert _scan(kit) == {}
    kit.terminal.set_screen(SESSION, list(screens.CLAUDE_APPROVAL_YES_NO))

    assert _scan(kit) == {key: "approved"}


def test_a_model_dialog_keypress_that_timed_out_is_never_repeated(tmp_path: Path) -> None:
    kit, session = dialog_kit(tmp_path)
    _deliver_but_time_out(kit)

    assert kit.supervisor.tick()[0].reason == f"revalidation-failed:{FAILED}"
    for _ in range(4):
        kit.clock.advance(APPROVAL_RECHECK_SECONDS)
        assert kit.supervisor.tick()[0].reason == "keep-model-unanswered"

    assert [text for _, text in kit.sent] == [KEEP_MODEL_KEYSTROKES]
    assert session.keep_model_stuck
    log = _log(tmp_path)
    assert log.count(f"reason={FAILED}") == 1
    assert "event=model_kept " not in log
    assert "reason=keep-model-unanswered" not in log


def test_a_failing_send_spends_the_attempt_budget_with_a_backoff(tmp_path: Path) -> None:
    kit, ref = _claude_session(tmp_path)
    session = kit.supervisor.sessions[ref.key()]
    kit.terminal.send_fails = True

    assert kit.supervisor.tick()[0].reason == "send-failed"
    record = kit.supervisor.store.records[session.pending_key]
    assert (record.state, record.attempts) == (ActionState.FAILED, 1)
    delay = (session.next_check_at - kit.clock.wall).total_seconds()
    assert delay == kit.supervisor.config.retry_delay(1)
    kit.clock.advance(2)
    assert kit.supervisor.tick()[0].reason == "waiting-for-reset"

    reasons = []
    for _ in range(10):
        kit.clock.advance(3600)
        harness.refresh_quota(kit)
        reasons.append(kit.supervisor.tick()[0].reason)
    assert reasons.count("send-failed") == Config().max_resume_attempts - 1
    assert reasons[-1] == "max-resume-attempts-reached"


def test_a_redrawn_prompt_cannot_renew_the_budget_of_failing_sends(tmp_path: Path) -> None:
    kit, _ = _claude_session(tmp_path)
    kit.terminal.send_fails = True
    reasons = []
    for number in range(8):
        kit.terminal.set_screen(SESSION, [*screens.CLAUDE_READY_TO_RESUME, f"  step {number}"])
        reasons.append(kit.supervisor.tick()[0].reason)
        kit.clock.advance(2)
    assert reasons.count("send-failed") == Config().max_resume_attempts
