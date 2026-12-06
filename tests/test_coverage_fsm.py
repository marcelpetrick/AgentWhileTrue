# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Supervisor edge paths: every one either refuses, defers or records evidence.

These cover the rarer refusal and bookkeeping branches of the state machine -
a missing quota source, a clock jump, a drifting process between the scan and
the keypress, a failed send inside a timed-retry episode, and reset anchoring
from evidence that cannot be parsed. None of them may ever send input where the
gate fails closed.
"""

from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from agent_while_true.classify import Classification, Confidence, ProcessClass
from agent_while_true.config import Config, Mode, Policy
from agent_while_true.fsm import APPROVE_KEYSTROKES
from agent_while_true.policy import Decision, capacity_idempotency_key
from agent_while_true.providers.base import PromptMatch
from agent_while_true.quota import Availability, QuotaWindow
from agent_while_true.state_store import ActionState
from agent_while_true.states import SessionState
from tests import screens
from tests.harness import build

BERLIN = ZoneInfo("Europe/Berlin")
#: The keep-model fixture's banner resets at a bare 2:08 PM, same day.
AFTER_RESET = datetime(2026, 11, 11, 17, 41, tzinfo=BERLIN)
BEFORE_RESET = datetime(2026, 11, 11, 12, 0, tzinfo=BERLIN)
TODAY_RESET = datetime(2026, 11, 11, 14, 8, tzinfo=BERLIN)
LIMIT = screens.CODEX_0_167_LIMIT_AFTER_KEEP_MODEL
DIALOG = screens.CODEX_0_167_KEEP_MODEL_DIALOG
TAB = "/Sessions/1"
OTHER = "/Sessions/2"
TMUX_ENV = frozenset({"HOME", "TMUX"})
HINT = "0" * 64


def _codex(tmp_path: Path, screen: list[str], *, now=AFTER_RESET, policy=None, provider="codex"):
    kit = build(tmp_path, now=now, config=Config(mode=Mode.AUTO, policy=policy or Policy()))
    info = kit.inspector.add_codex(3421)
    ref = kit.terminal.add(TAB, shell_pid=100, foreground_pid=info.pid, screen=list(screen))
    kit.supervisor.select(ref, info.identity, provider, "synthetic")
    return kit, kit.supervisor.sessions[ref.key()]


def _claude(kit, tab: str, pid: int, tty: str):
    info = kit.inspector.add_claude(pid, tty=tty)
    ref = kit.terminal.add(
        tab, shell_pid=pid - 1, foreground_pid=pid, screen=list(screens.CLAUDE_APPROVAL_YES_NO)
    )
    kit.supervisor.select(ref, info.identity, "claude", "claude")
    return ref.key()


def _log(tmp_path: Path) -> str:
    return (tmp_path / "agent-while-true.log").read_text(encoding="utf-8")


def _under_tmux(kit, pid: int) -> None:
    """The same process identity, now visibly running under a multiplexer."""
    info = kit.inspector.processes[pid]
    kit.inspector.processes[pid] = replace(info, environ_keys=TMUX_ENV)


# -- observation and the tick ----------------------------------------------


def test_only_an_agent_observation_counts_as_an_agent(tmp_path: Path) -> None:
    kit, session = _codex(tmp_path, screens.CODEX_ACTIVE)
    shell = kit.inspector.add_shell(4000, tty="pts/9")
    shell_ref = kit.terminal.add(OTHER, shell_pid=4000, foreground_pid=shell.pid)

    assert kit.supervisor.observe(session.ref).is_agent
    assert not kit.supervisor.observe(shell_ref).is_agent


def test_a_provider_without_a_quota_source_is_never_treated_as_available(
    tmp_path: Path,
) -> None:
    # Same-model capacity continuation is the action that needs fresh quota.
    kit, session = _codex(tmp_path, screens.CODEX_MODEL_CAPACITY)
    del kit.supervisor.quota_sources["codex"]

    decision = kit.supervisor.tick()[0]

    assert not decision.allowed
    assert kit.sent == []
    quota = kit.supervisor.observe(session.ref).quota
    assert quota.availability is Availability.UNKNOWN
    assert quota.note == "no-source-configured"


def test_a_clock_jump_turns_a_sent_continuation_back_into_verification(tmp_path: Path) -> None:
    kit, session = _codex(tmp_path, LIMIT)
    session.state = SessionState.CONTINUE_SENT
    session.next_check_at = AFTER_RESET + timedelta(minutes=5)
    session.verify_after = AFTER_RESET + timedelta(seconds=5)
    session.retry_active_since = AFTER_RESET

    kit.supervisor._invalidate_schedules(AFTER_RESET)

    assert session.state is SessionState.VERIFYING
    assert session.next_check_at is None
    assert session.verify_after is None
    assert session.retry_active_since is None
    assert "time_jump_detected" in _log(tmp_path)
    assert kit.sent == []


# -- the gate --------------------------------------------------------------


def test_an_unsettled_capacity_continuation_blocks_a_second_one(tmp_path: Path) -> None:
    kit, session = _codex(tmp_path, screens.CODEX_MODEL_CAPACITY)
    key = capacity_idempotency_key(session.ref, session.identity)
    kit.supervisor.store.plan(
        key, provider="codex", session=session.ref.key(), process=session.describe_process()
    )
    kit.supervisor.store.mark(key, ActionState.SENT)

    decision = kit.supervisor._decide(session, kit.supervisor.observe(session.ref))

    assert decision == Decision(False, "capacity-action-unsettled")
    assert kit.sent == []


def test_an_unscheduled_retry_episode_leaves_the_gate_decision_unchanged(
    tmp_path: Path,
) -> None:
    kit, session = _codex(tmp_path, screens.CODEX_ACTIVE)
    observation = kit.supervisor.observe(session.ref)
    baseline = kit.supervisor._decide(session, observation)
    kit.supervisor.store.ensure_episode(
        "episode-1",
        provider="codex",
        session=session.ref.key(),
        process=session.describe_process(),
        prompt_key=HINT,
        reset_at=TODAY_RESET.isoformat(),
        first_seen_at=TODAY_RESET.isoformat(),
    )
    session.retry_episode_key = "episode-1"
    assert not kit.supervisor.store.get_episode("episode-1").next_retry_at

    assert kit.supervisor._decide(session, observation) == baseline


# -- anchoring a printed reset ---------------------------------------------


def _limit_observation(kit, session):
    observation = kit.supervisor.observe(session.ref)
    assert observation.recognition is not None
    assert observation.recognition.reset_at is not None
    return observation


def test_a_reset_without_its_banner_row_is_not_anchored(tmp_path: Path) -> None:
    kit, session = _codex(tmp_path, LIMIT)
    observation = _limit_observation(kit, session)
    stripped = replace(
        observation,
        recognition=replace(
            observation.recognition,
            matches=tuple(
                match
                for match in observation.recognition.matches
                if match.id != "codex/try-again-at"
            ),
        ),
    )

    assert kit.supervisor._anchor_reset(session, stripped) is stripped
    assert session.reset_at is None
    assert session.reset_prompt_key == ""


def test_an_unparseable_banner_row_is_not_anchored(tmp_path: Path) -> None:
    kit, session = _codex(tmp_path, LIMIT)
    observation = _limit_observation(kit, session)
    banner = next(m for m in observation.recognition.matches if m.id == "codex/try-again-at")
    garbled = replace(
        observation,
        recognition=replace(
            observation.recognition,
            matches=(PromptMatch(banner.pattern, line="no clock", context="still no clock"),),
        ),
    )

    assert kit.supervisor._anchor_reset(session, garbled) is garbled
    assert session.reset_at is None
    assert session.reset_first_seen is None


def test_a_new_banner_is_dated_from_the_first_sighting_not_from_now(tmp_path: Path) -> None:
    kit, session = _codex(tmp_path, LIMIT)
    first_seen = datetime(2026, 11, 10, 9, 0, tzinfo=BERLIN)
    session.reset_first_seen = first_seen

    anchored = kit.supervisor._anchor_reset(session, _limit_observation(kit, session))

    # Codex's bare clock is same-day relative to the first sighting.
    assert anchored.recognition.reset_at == TODAY_RESET - timedelta(days=1)
    assert session.reset_at == TODAY_RESET - timedelta(days=1)
    assert session.reset_first_seen == first_seen


def test_fresh_matching_provider_evidence_confirms_an_existing_episode(tmp_path: Path) -> None:
    kit, session = _codex(
        tmp_path, LIMIT, now=BEFORE_RESET, policy=Policy(allow_codex_auto_resume=True)
    )
    kit.supervisor.tick()
    episode = kit.supervisor.store.get_episode(session.retry_episode_key)
    assert episode is not None
    assert not episode.reset_confirmed

    kit.clock.advance(60)
    kit.quota["codex"].observed_at = kit.clock.wall
    kit.quota["codex"].windows = (QuotaWindow("session", 100.0, TODAY_RESET),)
    kit.supervisor.tick()

    assert kit.supervisor.store.get_episode(session.retry_episode_key).reset_confirmed
    assert kit.sent == []  # confirmation of the reset is not availability


# -- acting ----------------------------------------------------------------


def test_a_failed_timed_continuation_send_reschedules_its_episode(tmp_path: Path) -> None:
    kit, session = _codex(tmp_path, LIMIT, policy=Policy(allow_codex_auto_resume=True))
    kit.terminal.send_fails = True

    decision = kit.supervisor.tick()[0]

    assert decision.reason == "send-failed"
    assert kit.sent == []
    assert session.state is SessionState.LIMIT_BLOCKED
    episode = kit.supervisor.store.get_episode(session.retry_episode_key)
    assert episode is not None
    assert not episode.pending_key
    due = datetime.fromisoformat(episode.next_retry_at)
    assert due > kit.clock.wall
    assert session.next_check_at == due
    assert "resume_send_failed" in _log(tmp_path)


def test_the_final_recheck_refuses_a_reserved_attempt_before_it_is_due(
    tmp_path: Path,
) -> None:
    kit, session = _codex(tmp_path, LIMIT, policy=Policy(allow_codex_auto_resume=True))
    # The banner is already anchored, so the recheck keeps this episode.
    kit.supervisor._anchor_reset(session, kit.supervisor.observe(session.ref))
    due = AFTER_RESET + timedelta(minutes=10)
    kit.supervisor.store.ensure_episode(
        "episode-1",
        provider="codex",
        session=session.ref.key(),
        process=session.describe_process(),
        prompt_key=session.reset_prompt_key,
        reset_at=TODAY_RESET.isoformat(),
        first_seen_at=TODAY_RESET.isoformat(),
    )
    kit.supervisor.store.update_episode("episode-1", next_retry_at=due.isoformat())
    session.retry_episode_key = "episode-1"

    decision = kit.supervisor._final_recheck(session, "episode-1-1", Decision(True, "ok"), True)

    assert decision == Decision(False, "retry-not-due", retry_at=due)
    assert kit.sent == []


def test_rescheduling_without_an_episode_changes_nothing(tmp_path: Path) -> None:
    kit, session = _codex(tmp_path, LIMIT)
    planned = AFTER_RESET + timedelta(minutes=3)
    session.next_check_at = planned

    kit.supervisor._schedule_retry(session, AFTER_RESET)

    assert session.next_check_at == planned
    assert kit.supervisor.store.episodes == {}


# -- auto-yes --------------------------------------------------------------


def test_auto_yes_yields_to_the_step_hook_between_two_answered_tabs(tmp_path: Path) -> None:
    kit = build(tmp_path, now=AFTER_RESET)
    first = _claude(kit, TAB, 4101, "pts/3")
    second = _claude(kit, OTHER, 4201, "pts/4")
    kit.supervisor.tick()
    steps: list[int] = []
    kit.supervisor.step_hook = lambda: steps.append(len(kit.sent))

    outcomes = kit.supervisor.approve_pending()

    assert outcomes == {first: "approved", second: "approved"}
    assert kit.sent == [(TAB, APPROVE_KEYSTROKES), (OTHER, APPROVE_KEYSTROKES)]
    # Exactly one yield, after the first answer and before the second.
    assert steps == [1]


def test_approval_without_an_exact_prompt_fingerprint_is_refused(tmp_path: Path) -> None:
    kit = build(tmp_path, now=AFTER_RESET)
    key = _claude(kit, TAB, 4101, "pts/3")
    kit.supervisor.tick()

    assert kit.supervisor.approve(key, "") == "no-exact-approval-prompt"
    assert kit.sent == []


def test_approval_is_refused_when_the_process_turns_out_to_run_under_tmux(
    tmp_path: Path,
) -> None:
    kit = build(tmp_path, now=AFTER_RESET)
    key = _claude(kit, TAB, 4101, "pts/3")
    kit.supervisor.tick()
    fingerprint = kit.supervisor.sessions[key].approval_fingerprint
    assert fingerprint
    _under_tmux(kit, 4101)

    assert kit.supervisor.approve(key, fingerprint) == "not-automatable:tmux-environment-marker"
    assert kit.sent == []


def test_approval_is_refused_when_the_foreground_changes_after_the_screen_read(
    tmp_path: Path,
) -> None:
    kit = build(tmp_path, now=AFTER_RESET)
    key = _claude(kit, TAB, 4101, "pts/3")
    kit.supervisor.tick()
    fingerprint = kit.supervisor.sessions[key].approval_fingerprint
    replacement = kit.inspector.add_claude(4999, start_time=999, tty="pts/3")
    kit.terminal.after_read = lambda tab: kit.terminal.set_foreground(tab, replacement.pid)

    assert kit.supervisor.approve(key, fingerprint) == "process-identity-changed"
    assert kit.sent == []
    assert "approval_refused" in _log(tmp_path)


# -- keeping the current model ---------------------------------------------


def test_keep_model_is_refused_when_the_process_is_replaced_before_the_keypress(
    tmp_path: Path,
) -> None:
    kit, session = _codex(tmp_path, DIALOG)
    replacement = kit.inspector.add_codex(9999, start_time=777)
    kit.terminal.after_read = lambda tab: kit.terminal.set_foreground(tab, replacement.pid)

    decision = kit.supervisor.tick()[0]

    assert decision.reason == "revalidation-failed:process-identity-changed"
    assert kit.sent == []
    assert session.kept_model_fingerprint == ""


def test_keep_model_is_refused_when_the_revalidating_read_is_not_automatable(
    tmp_path: Path,
) -> None:
    kit, _ = _codex(tmp_path, DIALOG)
    kit.terminal.after_read = lambda tab: _under_tmux(kit, 3421)

    decision = kit.supervisor.tick()[0]

    assert decision.reason == "revalidation-failed:not-automatable:tmux-environment-marker"
    assert kit.sent == []
    assert "model_keep_refused" in _log(tmp_path)


def test_a_failed_keep_model_keypress_is_not_recorded_as_kept(tmp_path: Path) -> None:
    kit, session = _codex(tmp_path, DIALOG)
    kit.terminal.send_fails = True

    decision = kit.supervisor.tick()[0]

    assert decision.reason == "revalidation-failed:send-failed:TerminalUnavailableError"
    assert kit.sent == []
    assert session.kept_model_fingerprint == ""
    assert session.kept_model_at is None


def test_keep_model_is_refused_for_a_session_marked_unsafe(tmp_path: Path) -> None:
    kit, session = _codex(tmp_path, DIALOG)
    session.unsafe_reason = "operator-marked"

    assert kit.supervisor.tick()[0].reason == "session-unsafe"
    assert kit.sent == []


def test_keep_model_is_refused_for_a_session_not_bound_as_codex(tmp_path: Path) -> None:
    kit, _ = _codex(tmp_path, DIALOG, provider="claude")

    assert kit.supervisor.tick()[0].reason == "unsupported-provider"
    assert kit.sent == []


def test_keep_model_is_refused_while_another_action_is_in_flight(tmp_path: Path) -> None:
    kit, session = _codex(tmp_path, DIALOG)
    kit.supervisor.store.plan(
        "other-action",
        provider="codex",
        session=session.ref.key(),
        process=session.describe_process(),
    )
    session.pending_key = "other-action"

    assert kit.supervisor.tick()[0].reason == "action-in-flight"
    assert kit.sent == []


def test_keep_model_is_refused_on_an_observation_that_is_not_automatable(
    tmp_path: Path,
) -> None:
    kit, session = _codex(tmp_path, DIALOG)
    observation = kit.supervisor.observe(session.ref)
    tmux = Classification(ProcessClass.TMUX, Confidence.HIGH, (), blocker="tmux-pane")

    decision = kit.supervisor._keep_model(session, replace(observation, classification=tmux))

    assert decision == Decision(allowed=False, reason="not-automatable:tmux-pane")
    assert kit.sent == []
