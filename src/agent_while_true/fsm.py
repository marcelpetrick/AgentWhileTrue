# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The supervisor: one tick of observe, decide, act, verify.

This module wires together everything the other modules provide and owns the
per-session state machine from section 27 of the vision. Three of its
responsibilities are load-bearing and worth naming.

**Revalidation before input.** :meth:`Supervisor.act` does not trust the
observation the decision was made from. It re-reads the foreground process, the
identity, the session reference and the screen, re-runs the recognizer and
re-runs the gate, and cancels on any drift. The window between deciding and
typing is exactly where "codex exited and zsh took the foreground" lives
(DANGER 2).

**Verification is a state, not a sleep.** After sending, the session moves to
``VERIFYING`` with a deadline. The next tick that passes the deadline re-reads
the screen and settles the action. Nothing blocks, so one wedged session cannot
stall the others.

**Suspend and clock changes.** Reset instants and the retry, grace and
verification deadlines are wall-clock times; only the approval, keep-model and
whip timers use the monotonic clock. When the two clocks disagree by more than
:data:`TIME_JUMP_THRESHOLD_SECONDS` across a tick, the machine was suspended or
the clock was corrected; every in-memory schedule is discarded and every session
is revalidated from scratch (DANGER 9 and 10). A smaller correction shifts those
deadlines by its own size.
"""

import hashlib
import json
import re
import time
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from typing import Final, Protocol

from agent_while_true import providers as provider_registry
from agent_while_true.activity import RunActivity
from agent_while_true.classify import Classification, Confidence, ProcessClass, classify
from agent_while_true.config import Config, Mode
from agent_while_true.logging_setup import EventLogger, get_logger
from agent_while_true.policy import (
    Decision,
    ResumeRequest,
    capacity_idempotency_key,
    evaluate,
    timed_retry_allowed,
)
from agent_while_true.proc import ProcessGoneError, ProcessIdentity, ProcessInfo
from agent_while_true.proc import identify as proc_identify
from agent_while_true.proc import inspect as proc_inspect
from agent_while_true.providers.base import (
    ActionKind,
    PromptKind,
    ProviderAdapter,
    Recognition,
    ResumeAction,
)
from agent_while_true.providers.timeparse import parse_reset
from agent_while_true.quota import Availability, QuotaSnapshot, QuotaSource, QuotaWindow, unknown
from agent_while_true.state_store import RetryEpisode, StateStore
from agent_while_true.states import ActionState, SessionState
from agent_while_true.terminal.base import SessionRef, TerminalAdapter, TerminalError

#: A wall-clock/monotonic divergence above this many seconds across one tick is
#: read as suspend/resume or a clock correction rather than as elapsed time.
TIME_JUMP_THRESHOLD_SECONDS = 30.0

#: How long after sending input to check whether it worked.
DEFAULT_VERIFY_DELAY_SECONDS = 5.0
RETRY_ACTIVITY_CONFIRM_SECONDS = 3.0

#: How long an answered permission box may stay on screen before auto-yes
#: takes it as an Enter that did not land. Long enough for Claude Code to
#: redraw after a real answer; short enough that a dropped Enter does not leave
#: an agent parked. The identical box then gets one more Enter, never a third.
#: A stall longer than this is indistinguishable from a dropped Enter: both
#: queued Enters then arrive, and the second lands on the next screen unchecked
#: (see "Auto-yes" in docs/ARCHITECTURE.md for why that is accepted).
APPROVAL_RECHECK_SECONDS: Final = 3.0
#: Bounded transport headroom for the existing 40-row permission box grammar.
CLAUDE_APPROVAL_CAPTURE_ROWS: Final = 80
#: More rows than any window shows, where a row left unread could change the answer.
WHOLE_WINDOW_ROWS: Final = 1000

#: A passed quota window older than this cannot date a new banner: a day less
#: the five-hour window with an hour of margin.
_WINDOW_DATE_MAX_AGE = timedelta(hours=18)

#: States in which a provider is holding the session on a usage limit. Seeing
#: one is what lets a later "usage limit has reset" affordance authorise input.
_LIMIT_STATES = frozenset(
    {SessionState.LIMIT_BLOCKED, SessionState.WAITING_FOR_RESET, SessionState.RESET_GRACE_PERIOD}
)

#: Where the foreground runs somewhere this supervisor does not automate.
_UNSUPPORTED_CLASSES = frozenset(
    {ProcessClass.SSH, ProcessClass.TMUX, ProcessClass.SCREEN, ProcessClass.CONTAINER}
)
_UNSUPPORTED_ANCESTRY = ("nested-terminal-ancestor=", "remote-ancestor=")


def _unsupported_environment(classification: Classification) -> bool:
    """SSH, a multiplexer or a container, on the process itself or above it."""
    return classification.process_class in _UNSUPPORTED_CLASSES or (
        classification.blocker or ""
    ).startswith(_UNSUPPORTED_ANCESTRY)


_NOT_AN_AGENT = Classification(ProcessClass.UNKNOWN, Confidence.NONE, (), blocker="process-gone")


class ProcessInspector(Protocol):
    """Reads process facts. Injectable so the loop is testable without /proc."""

    def inspect(self, pid: int) -> ProcessInfo | None: ...

    def identify(self, pid: int) -> ProcessIdentity | None: ...


class SystemInspector:
    """The real ``/proc``-backed inspector."""

    def inspect(self, pid: int) -> ProcessInfo | None:
        try:
            return proc_inspect(pid)
        except ProcessGoneError, OSError:
            return None

    def identify(self, pid: int) -> ProcessIdentity | None:
        try:
            return proc_identify(pid)
        except ProcessGoneError, OSError:
            return None


@dataclass(frozen=True, slots=True)
class Observation:
    """One reading of one session at one instant."""

    ref: SessionRef
    at: datetime
    foreground_pid: int
    identity: ProcessIdentity | None
    info: ProcessInfo | None
    classification: Classification
    provider: ProviderAdapter | None
    recognition: Recognition | None
    quota: QuotaSnapshot
    #: The screen was read and shows text. A failed or empty read carries no
    #: recognition: it is not evidence that anything left the screen.
    screen_read: bool = False

    @property
    def is_agent(self) -> bool:
        return self.provider is not None

    @property
    def unread(self) -> bool:
        """An agent holds the foreground, but its screen gave nothing to read."""
        return self.provider is not None and not self.screen_read

    @property
    def unusable_reason(self) -> str:
        """Why an observation without an automatable, recognised screen is refused."""
        if self.classification.automatable and self.unread:
            return "screen-unreadable"
        return f"not-automatable:{self.classification.blocker or 'unknown'}"


@dataclass(slots=True)
class SupervisedSession:
    """A session the user selected, plus everything remembered about it."""

    ref: SessionRef
    identity: ProcessIdentity
    provider_name: str
    title: str = ""
    account_label: str = "unavailable"
    #: Whether the account e-mail was looked up (display only, memory only);
    #: until then ``account_label`` holds the cheap profile name alone.
    account_resolved: bool = False
    state: SessionState = SessionState.DISCOVERED
    reset_at: datetime | None = None
    next_check_at: datetime | None = None
    last_reason: str = ""
    decision_at: datetime | None = None
    observed_at: datetime | None = None
    observed_state: str = "not observed"
    matched_ids: tuple[str, ...] = ()
    reported_refusal: str = ""
    last_fingerprint: str = ""
    pending_key: str = ""
    run_action_key: str = ""
    run_action_kind: str = ""
    capacity_first_seen: datetime | None = None
    reset_prompt_key: str = ""
    #: The reset that ``reset_prompt_key`` was anchored to. ``reset_at`` is what
    #: the last screen printed, which can be another prompt's.
    reset_anchor: datetime | None = None
    reset_first_seen: datetime | None = None
    retry_episode_key: str = ""
    retry_active_since: datetime | None = None
    verify_after: datetime | None = None
    #: Sends since the last verified resume or confirmed work, without timed
    #: trials: their episode has its own budget. The store counts attempts per
    #: prompt; this counts them per session, so a screen that keeps changing
    #: cannot mint a fresh attempt budget on every tick.
    attempts_since_success: int = 0
    #: A limit was observed on this process since its last verified resume.
    #: Held in memory only: after a restart the reset affordance needs a fresh
    #: sighting, and until then it is refused.
    limit_seen: bool = False
    #: The exact tested approval prompt was on the last observed screen.
    approval_exact: bool = False
    #: Fingerprint of that permission box, the one the dashboard showed.
    approval_fingerprint: str = ""
    #: Which frame check an unsupported permission layout failed; metadata only.
    approval_layout: str = ""
    #: That box's text-free row structure, logged with the layout; metadata only.
    approval_shape: str = ""
    #: A refused footer's hint words with every other token masked; metadata only.
    approval_footer: str = ""
    #: The danger rule that leaves an otherwise exact box to the operator.
    approval_danger: str = ""
    #: The last permission box auto-yes answered. The same box is answered
    #: once until a scan sees it gone: a second Enter while Claude redraws
    #: would land in whatever comes next. Only when the identical box is still
    #: there after :data:`APPROVAL_RECHECK_SECONDS` is it answered once more.
    approved_fingerprint: str = ""
    #: Monotonic time of the last Enter sent onto ``approved_fingerprint``.
    #: ``None`` when that send failed: the key may have landed, so the box
    #: stays answered, but it never earns the extra Enter.
    approved_at: float | None = None
    #: That box has had its one extra Enter; it never gets a third.
    approval_resent: bool = False
    #: The box outlived its last Enter or its send failed; reported once.
    approval_stuck: bool = False
    #: The model-switch dialog this watcher answered with "Keep current model",
    #: when (``None`` if that send failed), and whether it is the operator's
    #: now (reported once, never pressed again). Cleared once a real read shows
    #: no such dialog.
    kept_model_fingerprint: str = ""
    kept_model_at: float | None = None
    keep_model_stuck: bool = False
    #: Fingerprint of the screen whose ask-mode question the operator declined.
    #: In memory only; cleared once a real read shows another screen.
    declined_fingerprint: str = ""
    #: The last refusal logged for a box, as (fingerprint, reason): the box is
    #: offered again on every scan, but the same refusal is logged only once.
    approval_reported: tuple[str, str] = ("", "")
    #: Why the observed process cannot be answered whatever its box shows.
    approval_blocker: str = ""
    #: Cached presentation/diagnostic reason; never an authorization decision.
    approval_status: str = "not-evaluated"
    approval_context: tuple[object, ...] = ()
    quota: QuotaSnapshot = field(
        default_factory=lambda: unknown("unknown", "none", "not-observed-yet")
    )

    def describe_process(self) -> str:
        return self.identity.key()

    def display_title(self) -> str:
        """Use the classified provider instead of a launcher's process name."""
        title = self.title or self.ref.session_id
        head, separator, tail = title.rpartition(":")
        if separator and tail.strip().lower() in {"node", "codex", "claude"}:
            return f"{head.rstrip()} : {self.provider_name.title()}"
        return title


ConfirmCallback = Callable[[Observation, Decision], bool]


@dataclass(slots=True)
class Supervisor:
    """Owns the supervised sessions and advances them one tick at a time."""

    terminal: TerminalAdapter
    config: Config
    store: StateStore
    quota_sources: dict[str, QuotaSource]
    log: EventLogger = field(default_factory=get_logger)
    inspector: ProcessInspector = field(default_factory=SystemInspector)
    confirm: ConfirmCallback | None = None
    now_fn: Callable[[], datetime] = lambda: datetime.now(UTC)
    monotonic_fn: Callable[[], float] = time.monotonic
    verify_delay: float = DEFAULT_VERIFY_DELAY_SECONDS
    #: Called between whole per-session steps of a scan, never between a
    #: session's revalidation and its send. The background service answers
    #: attached dashboards here so a slow scan cannot starve them; the hook
    #: must not change policy, mode or selections.
    step_hook: Callable[[], None] | None = None

    sessions: dict[str, SupervisedSession] = field(default_factory=dict)
    activity: RunActivity = field(default_factory=RunActivity)
    #: One undelivered reminder per tab, in memory only, never persisted.
    whip_queue: dict[str, QueuedWhip] = field(default_factory=dict)
    _last_wall: datetime | None = None
    _last_monotonic: float | None = None
    _whip_background: bool = False

    # -- selection ---------------------------------------------------------

    def select(
        self,
        ref: SessionRef,
        identity: ProcessIdentity,
        provider: str,
        title: str,
        account_label: str = "unavailable",
        *,
        account_resolved: bool = False,
    ) -> None:
        """Bind a user selection to a concrete identity.

        The binding is to the identity, never to the tab's numeric label, so a
        tab that closes and is later recreated with the same number does not
        inherit the selection (vision DANGER 20).
        """
        self.sessions[ref.key()] = SupervisedSession(
            ref=ref,
            identity=identity,
            provider_name=provider,
            title=title,
            account_label=account_label,
            account_resolved=account_resolved,
        )
        self.log.info(
            "session_selected",
            provider=provider,
            session=ref.key(),
            pid=identity.pid,
            process=identity.key(),
            tty=identity.tty,
        )

    # -- observation -------------------------------------------------------

    def observe(self, ref: SessionRef, *, now: datetime | None = None) -> Observation:
        """Read everything about one session, without deciding anything."""
        moment = now or self.now_fn()
        try:
            foreground_pid = self.terminal.foreground_pid(ref)
        except TerminalError:
            foreground_pid = 0
        if foreground_pid <= 0:
            return Observation(
                ref=ref,
                at=moment,
                foreground_pid=0,
                identity=None,
                info=None,
                classification=_NOT_AN_AGENT,
                provider=None,
                recognition=None,
                quota=unknown("unknown", "none", "session-gone"),
            )

        info = self.inspector.inspect(foreground_pid)
        if info is None:
            return Observation(
                ref=ref,
                at=moment,
                foreground_pid=foreground_pid,
                identity=None,
                info=None,
                classification=_NOT_AN_AGENT,
                provider=None,
                recognition=None,
                quota=unknown("unknown", "none", "process-gone"),
            )

        classification = classify(info)
        provider = provider_registry.for_process_class(classification.process_class)
        recognition = None
        screen_read = False
        if provider is not None:
            lines = self._read_screen(ref, self.config.visible_lines)
            screen_read = bool(lines)
            recognition = provider.recognise(lines, now=moment) if screen_read else None
            capture = (
                self._approval_capture_rows(recognition, len(lines))
                if recognition is not None and classification.automatable
                else 0
            )
            if capture > self.config.visible_lines:
                # Reread once with bounded headroom; never widen the grammar or
                # retain an older prompt/veto when the new screen differs.
                lines = self._read_screen(ref, capture)
                screen_read = bool(lines)
                try:
                    fresh_pid = self.terminal.foreground_pid(ref)
                except TerminalError:
                    fresh_pid = 0
                try:
                    fresh_info = self.inspector.inspect(fresh_pid) if fresh_pid > 0 else None
                    fresh_classification = classify(fresh_info) if fresh_info is not None else None
                except ProcessGoneError, OSError:
                    fresh_info = None
                    fresh_classification = None
                if (
                    fresh_pid != foreground_pid
                    or fresh_info is None
                    or fresh_info.identity != info.identity
                    or fresh_classification != classification
                ):
                    return Observation(
                        ref=ref,
                        at=moment,
                        foreground_pid=fresh_pid,
                        identity=None,
                        info=fresh_info,
                        classification=_NOT_AN_AGENT,
                        provider=None,
                        recognition=None,
                        quota=unknown("unknown", "none", "process-changed"),
                    )
                info = fresh_info
                recognition = provider.recognise(lines, now=moment) if screen_read else None

        return Observation(
            ref=ref,
            at=moment,
            foreground_pid=foreground_pid,
            identity=info.identity,
            info=info,
            classification=classification,
            provider=provider,
            recognition=recognition,
            quota=self._quota(provider, foreground_pid),
            screen_read=screen_read,
        )

    def _approval_capture_rows(self, recognition: Recognition, rows_read: int) -> int:
        """How many rows a permission box needs, or 0 when the first read will do."""
        if recognition.provider == "codex":
            # A command can print a complete approval title of its own. Such a
            # box looks exact while the real title, and the start of the real
            # command, lie above the rows that were read.
            return (
                WHOLE_WINDOW_ROWS
                if recognition.approval_prompt and rows_read >= self.config.visible_lines
                else 0
            )
        # Claude's permission grammar permits its solid rule up to 40 rows above
        # the question, plus the menu/footer below it. A 40-row transport tail
        # can therefore clip a valid frame.
        return (
            CLAUDE_APPROVAL_CAPTURE_ROWS
            if recognition.state is SessionState.APPROVAL_PENDING
            and not recognition.approval_prompt
            else 0
        )

    def _read_screen(self, ref: SessionRef, rows: int) -> list[str]:
        """The visible rows, or none at all when the read failed or shows no text."""
        try:
            lines = self.terminal.read_visible_text(ref, rows)
        except TerminalError:
            return []
        return lines if any(line.strip() for line in lines) else []

    def _quota(self, provider: ProviderAdapter | None, pid: int) -> QuotaSnapshot:
        if provider is None:
            return unknown("unknown", "none", "not-an-agent")
        source = self.quota_sources.get(provider.name)
        if source is None:
            return unknown(provider.name, "none", "no-source-configured")
        return source.snapshot(pid=pid)

    # -- the tick ----------------------------------------------------------

    def tick(self) -> list[Decision]:
        """Advance every supervised session once."""
        now = self.now_fn()
        if self._detect_time_jump(now):
            self._invalidate_schedules(now)
        self._warm_quota_sources()
        decisions = []
        for session in list(self.sessions.values()):
            decision = self._advance(session, now)
            session.last_reason = decision.reason
            session.decision_at = now
            # Count refusal episodes, not every poll of the same blocked prompt.
            refusal = (
                decision.reason
                if not decision.allowed
                and decision.reason
                not in {
                    "verifying",
                    "waiting-for-reset",
                    "declined-by-user",
                    "send-failed",
                    "keep-model-awaiting-transition",
                    "screen-unreadable",
                }
                # A keypress whose send failed was reported when it failed.
                and not (
                    decision.reason == "keep-model-unanswered" and session.kept_model_at is None
                )
                and not decision.reason.startswith(("revalidation-failed:", "verify:"))
                # A stuck model-switch dialog alone on the screen reads as a warning.
                and (
                    decision.reason == "keep-model-unanswered"
                    or session.observed_state not in {"ACTIVE", "LIMIT_WARNING", "APPROVAL_PENDING"}
                )
                else ""
            )
            if refusal and refusal != session.reported_refusal:
                self.log.info(
                    "resume_refused",
                    provider=session.provider_name,
                    reason=refusal,
                    session=session.ref.key(),
                    process=session.describe_process(),
                    episode=session.retry_episode_key,
                    attempt=self._retry_attempt(session),
                    patterns=_patterns_version(session),
                )
            if decision.reason != "screen-unreadable":
                session.reported_refusal = refusal
            decisions.append(decision)
            self.between_steps()
        return decisions

    def between_steps(self) -> None:
        """Give the step hook a turn; a scan is otherwise uninterruptible."""
        if self.step_hook is not None:
            self.step_hook()

    def _warm_quota_sources(self) -> None:
        """Observe every selected account before any session decision is made."""
        for session in self.sessions.values():
            source = self.quota_sources.get(session.provider_name)
            if source is None:
                continue
            # This warm-up only populates account-bound quota caches. The live
            # foreground PID is independently re-read by observe() before any
            # decision, and again immediately before an action.
            source.snapshot(pid=session.identity.pid)
            self.between_steps()

    def _detect_time_jump(self, now: datetime) -> bool:
        monotonic = self.monotonic_fn()
        previous_wall, previous_monotonic = self._last_wall, self._last_monotonic
        self._last_wall, self._last_monotonic = now, monotonic
        if previous_wall is None or previous_monotonic is None:
            return False
        wall_elapsed = (now - previous_wall).total_seconds()
        monotonic_elapsed = monotonic - previous_monotonic
        return abs(wall_elapsed - monotonic_elapsed) > TIME_JUMP_THRESHOLD_SECONDS

    def _invalidate_schedules(self, now: datetime) -> None:
        """Throw away every pending schedule after a suspend or clock change."""
        for session in self.sessions.values():
            session.next_check_at = None
            session.verify_after = None
            session.retry_active_since = None
            if session.state is SessionState.CONTINUE_SENT:
                session.state = SessionState.VERIFYING
        self.log.warning("time_jump_detected", sessions=len(self.sessions), at=now)

    def _advance(self, session: SupervisedSession, now: datetime) -> Decision:
        if session.verify_after is not None:
            if now < session.verify_after:
                return self._skip(session, "verifying")
            return self._verify(session, now)
        sent = self.store.records.get(session.pending_key)
        if (
            sent is not None
            and sent.state is ActionState.SENT
            and self.config.mode is not Mode.OBSERVE
        ):
            # A clock jump or an observe period dropped the deadline, not the
            # action: until it is settled, everything else refuses this tab.
            return self._verify(session, now)

        previous_deadline = session.next_check_at
        observation = self._anchor_reset(session, self.observe(session.ref, now=now))
        capacity_key = capacity_idempotency_key(session.ref, session.identity)
        capacity_record = self.store.records.get(capacity_key)
        if capacity_record is not None and (
            capacity_record.provider != "codex"
            or capacity_record.session != session.ref.key()
            or capacity_record.process != session.describe_process()
        ):
            return Decision(False, "capacity-state-invalid")
        if (
            session.provider_name == "codex"
            and capacity_record is not None
            and capacity_record.state is ActionState.SENT
        ):
            session.pending_key = capacity_key
            return self._verify(session, now)
        if observation.unread and observation.identity == session.identity:
            # Nothing was seen: only the displayed evidence is cleared. The
            # state, answered prompts and an earlier attempt's backoff stay.
            self._remember_observation(session, observation)
            session.retry_active_since = None
            return self._skip(session, "screen-unreadable")
        if (
            observation.recognition is not None
            and observation.recognition.state is SessionState.CAPACITY_BLOCKED
        ):
            # Retain any old quota episode in the store, but do not use its
            # reset anchor, schedule or attempt budget for model capacity.
            session.retry_episode_key = ""
            session.retry_active_since = None
        if self._retry_activity_confirmed(session, observation):
            self._finish_episode(session)
        self._prepare_retry(session, observation)
        episode = self.store.get_episode(session.retry_episode_key)
        if episode and episode.pending_key:
            pending = self.store.records.get(episode.pending_key)
            if pending is not None and pending.state is ActionState.SENT:
                session.pending_key = pending.key
                return self._verify(session, now)
            if pending is not None and pending.is_settled and self.config.mode is not Mode.OBSERVE:
                # The watcher stopped between settling the record and releasing
                # the episode. The outcome is known, so only the attempt is spent.
                self._schedule_retry(session, episode, now)
        # Only after any persisted continuation was verified: that attempt is
        # settled before the dialog it may have caused gets its keypress.
        if observation.recognition is not None and observation.recognition.keep_model_fingerprint:
            decision = self._keep_model(session, observation)
            self._record_state(session, observation, decision)
            return decision
        decision = self._decide(session, observation)
        # Waiting gates input, never observation. New/manual activity is always
        # reflected even when a provider reset is hours away.
        if (
            self._timed_episode(session, observation.recognition) is None
            and previous_deadline is not None
            and now < previous_deadline
            and decision.allowed
            and observation.recognition is not None
            and observation.recognition.screen_fingerprint == session.last_fingerprint
        ):
            decision = replace(
                decision, allowed=False, reason="waiting-for-reset", retry_at=previous_deadline
            )
        self._record_state(session, observation, decision)

        if not decision.allowed:
            return decision
        if decision.requires_confirmation and session.declined_fingerprint:
            # The same prompt is still there, and it was already answered "no".
            return Decision(allowed=False, reason="declined-by-user", action=decision.action)
        if decision.requires_confirmation and not self._confirmed(observation, decision):
            session.declined_fingerprint = session.last_fingerprint
            self.log.info(
                "resume_declined_by_user",
                provider=session.provider_name,
                session=session.ref.key(),
                process=session.describe_process(),
            )
            return Decision(allowed=False, reason="declined-by-user", action=decision.action)

        return self.act(session, observation, decision)

    def _skip(self, session: SupervisedSession, reason: str) -> Decision:
        return Decision(allowed=False, reason=reason, retry_at=session.next_check_at)

    def _confirmed(self, observation: Observation, decision: Decision) -> bool:
        if self.confirm is None:
            # Ask mode with no way to ask is not permission; it is a refusal.
            return False
        return self.confirm(observation, decision)

    def _decide(self, session: SupervisedSession, observation: Observation) -> Decision:
        if observation.recognition is None or observation.provider is None:
            reason = "process-gone" if observation.identity is None else observation.unusable_reason
            return Decision(allowed=False, reason=reason)
        decision = evaluate(self._request(session, observation))
        if observation.recognition.state is SessionState.CAPACITY_BLOCKED:
            if session.capacity_first_seen is None:
                session.capacity_first_seen = observation.at
            record = self.store.records.get(decision.idempotency_key)
            if record is not None and record.state is ActionState.SENT:
                return Decision(False, "capacity-action-unsettled")
            if not decision.allowed:
                return decision
            first = session.capacity_first_seen
            delay = 5.0
            if record is not None and record.state in {ActionState.FAILED, ActionState.VERIFIED}:
                try:
                    first = datetime.fromisoformat(record.updated_at)
                except ValueError:
                    return Decision(False, "capacity-state-invalid")
                if first.tzinfo is None:
                    return Decision(False, "capacity-state-invalid")
                delay = max(5.0, self.config.retry_delay(record.attempts + 1))
            due = first + timedelta(seconds=delay)
            if observation.at < due:
                return replace(
                    decision, allowed=False, reason="capacity-retry-not-due", retry_at=due
                )
            return decision
        episode = self.store.get_episode(session.retry_episode_key)
        if episode and observation.identity == session.identity:
            if episode.pending_key:
                return Decision(allowed=False, reason="retry-attempt-unsettled")
            if self._timed_episode(session, observation.recognition) is None:
                return decision
            if episode.exhausted or episode.completed:
                return Decision(allowed=False, reason="retry-budget-exhausted")
            if episode.next_retry_at:
                due = datetime.fromisoformat(episode.next_retry_at)
                if observation.at < due and decision.allowed:
                    return replace(
                        decision, allowed=False, reason="waiting-for-reset", retry_at=due
                    )
        return decision

    def _timed_episode(
        self, session: SupervisedSession, recognition: Recognition | None
    ) -> RetryEpisode | None:
        """The retry episode that governs this screen: only a limit composer's.

        Claude's wait menu or an Enter prompt after the same limit is another
        action, with its own evidence and attempt budget.
        """
        if recognition is None or not recognition.retry_prompt:
            return None
        return self.store.get_episode(session.retry_episode_key)

    def _retry_attempt(self, session: SupervisedSession) -> str:
        episode = self.store.get_episode(session.retry_episode_key)
        return f"{episode.attempts if episode else 0}/{len(self.config.retry_schedule)}"

    def _anchor_reset(self, session: SupervisedSession, observation: Observation) -> Observation:
        recognition = observation.recognition
        # Codex anchors every printed reset; Claude only its exact limit
        # composer, the one Claude screen that can receive a timed trial.
        anchored = recognition is not None and (
            recognition.provider == "codex"
            or (recognition.provider == "claude" and recognition.retry_prompt)
        )
        if recognition is None or not anchored or observation.identity != session.identity:
            return observation
        if recognition.reset_at is None:
            return observation
        texts = sorted(
            {
                " ".join(
                    (
                        match.line if parse_reset(match.line, observation.at) else match.context
                    ).split()
                )
                for match in recognition.matches
                if match.id in _RESET_HINT_IDS
            }
        )
        if not texts:
            return observation
        hint = hashlib.sha256(json.dumps(texts).encode()).hexdigest()
        saved = self.store.find_episode(
            provider=recognition.provider,
            session=session.ref.key(),
            process=session.describe_process(),
            prompt_key=hint,
        )
        # An absolute provider window can distinguish a genuinely new limit
        # from the same time-only banner returning after a transient redraw.
        dated = [
            window.resets_at
            for window in observation.quota.windows
            if window.resets_at is not None
            and abs((observation.at - window.resets_at).total_seconds()) <= 86400
            and all(
                parse_reset(
                    text,
                    window.resets_at.replace(second=0, microsecond=0) - timedelta(seconds=1),
                )
                == window.resets_at.replace(second=0, microsecond=0)
                for text in texts
            )
        ]
        newer_reset = (
            max(dated)
            if dated
            and saved is not None
            and not saved.pending_key
            and not observation.quota.is_stale(observation.at)
            and observation.quota.observed_at is not None
            and observation.quota.observed_at > datetime.fromisoformat(saved.reset_at)
            and max(dated) > datetime.fromisoformat(saved.reset_at)
            else None
        )
        if newer_reset is not None:
            reset = newer_reset.replace(second=0, microsecond=0)
            session.reset_first_seen = observation.at
            session.retry_episode_key = ""
            session.retry_active_since = None
        elif hint == session.reset_prompt_key and session.reset_anchor is not None:
            reset = session.reset_anchor
        elif saved is not None:
            reset = datetime.fromisoformat(saved.reset_at)
            session.reset_first_seen = datetime.fromisoformat(saved.first_seen_at)
        else:
            reference = session.reset_first_seen or observation.at
            if session.reset_first_seen is None:
                # Absolute window timestamps can date a prompt on restart.
                # Even stale evidence may anchor a date, never availability.
                if dated:
                    reference = max(dated).replace(second=0, microsecond=0) - timedelta(seconds=1)
            same_day = observation.provider is not None and (
                observation.provider.undated_reset_is_same_day
            )
            horizon = (
                observation.provider.undated_reset_horizon(recognition.matched_ids)
                if observation.provider is not None
                else None
            )

            def dated_from(moment: datetime) -> datetime | None:
                parsed = (
                    parse_reset(text, moment, same_day=same_day, horizon=horizon) for text in texts
                )
                return max((value for value in parsed if value is not None), default=None)

            printed = dated_from(reference)
            if session.reset_anchor is not None and printed != session.reset_anchor:
                # Not a redraw of the anchored limit but another one: the agent
                # may have worked unobserved since, so the old sighting says
                # nothing about the day this clock means.
                reference = max(reference, observation.at)
                own = [
                    window.resets_at.replace(second=0, microsecond=0)
                    for window in observation.quota.windows
                    if window.resets_at is not None
                    and window.resets_at in dated
                    and _dates_new_limit(window, observation, session.reset_anchor)
                ]
                if own:
                    # First read after its reset: only the window knows the day.
                    reference = max(own) - timedelta(seconds=1)
                printed = dated_from(reference)
            if printed is None:
                return observation
            reset = printed
            session.reset_first_seen = reference
            session.retry_episode_key = ""
        session.reset_prompt_key = hint
        session.reset_anchor = reset
        session.reset_at = reset
        return replace(observation, recognition=replace(recognition, reset_at=reset))

    def _retry_activity_confirmed(
        self, session: SupervisedSession, observation: Observation
    ) -> bool:
        """Require two working observations before settling a retry budget.

        A reset anchor without an episode counts too: outside full-auto a limit
        leaves only its first sighting, which would misdate tomorrow's banner.
        """
        recognition = observation.recognition
        if not (
            (
                session.retry_episode_key
                or session.reset_first_seen is not None
                or session.attempts_since_success
                or session.pending_key.startswith("capacity-")
                # An observe period forgets the episode but not its sent action.
                or self._episode_awaiting(session.pending_key) is not None
            )
            and observation.screen_read
            and observation.identity == session.identity
            and recognition is not None
            and _recovery_progress(recognition)
        ):
            session.retry_active_since = None
            return False
        if session.retry_active_since is None:
            session.retry_active_since = observation.at
            return False
        return (
            observation.at - session.retry_active_since
        ).total_seconds() >= RETRY_ACTIVITY_CONFIRM_SECONDS

    def _finish_episode(self, session: SupervisedSession) -> None:
        # Ask mode still holds the input lock; only an observer must not write.
        # The episode may be gone: regaining control reloads the store, and the
        # controller before us can have finished it or the file can be damaged.
        episode = self.store.get_episode(session.retry_episode_key)
        if episode is not None and self.config.mode is not Mode.OBSERVE:
            self.store.update_episode(
                episode.key,
                completed=True,
                exhausted=episode.attempts >= len(self.config.retry_schedule),
                pending_key="",
                next_retry_at="",
            )
        if not self.action_in_flight(session):
            session.pending_key = ""
        session.attempts_since_success = 0
        session.retry_episode_key = ""
        session.retry_active_since = None
        session.reset_prompt_key = ""
        session.reset_anchor = None
        session.reset_first_seen = None
        session.reset_at = None
        session.next_check_at = None

    def _prepare_retry(self, session: SupervisedSession, observation: Observation) -> None:
        recognition = observation.recognition
        if not (
            recognition is not None
            and timed_retry_allowed(self.config, recognition)
            and recognition.reset_at is not None
            and session.reset_first_seen is not None
            and observation.identity == session.identity
            and self.store.retry_state_valid
        ):
            return
        key = hashlib.sha256(
            json.dumps(
                [
                    recognition.provider,
                    session.ref.key(),
                    session.describe_process(),
                    recognition.reset_at.isoformat(),
                ]
            ).encode()
        ).hexdigest()
        reset_confirmed = not observation.quota.is_stale(observation.at) and any(
            window.resets_at is not None
            and window.resets_at.replace(second=0, microsecond=0) == recognition.reset_at
            for window in observation.quota.windows
        )
        episode = self.store.ensure_episode(
            key,
            provider=recognition.provider,
            session=session.ref.key(),
            process=session.describe_process(),
            prompt_key=session.reset_prompt_key,
            reset_at=recognition.reset_at.isoformat(),
            first_seen_at=session.reset_first_seen.isoformat(),
            reset_confirmed=reset_confirmed,
        )
        if reset_confirmed and not episode.reset_confirmed:
            episode = self.store.update_episode(key, reset_confirmed=True)
        session.retry_episode_key = key
        if episode.completed and not episode.pending_key:
            # A returning identical limit inherits every attempt already
            # spent; a working redraw must never mint a fresh budget.
            episode = self.store.update_episode(key, completed=False)
            self._schedule_retry(session, episode, observation.at)
            episode = self.store.episodes[key]
        if not episode.next_retry_at and not episode.attempts and not episode.completed:
            due = recognition.reset_at + timedelta(seconds=self.config.retry_schedule[0])
            self.store.update_episode(key, next_retry_at=due.isoformat())
            self.log.info(
                "resume_retry_scheduled",
                provider=recognition.provider,
                session=session.ref.key(),
                process=session.describe_process(),
                episode=key,
                attempt=f"1/{len(self.config.retry_schedule)}",
                due_at=due,
                delay=self.config.retry_schedule[0],
            )

    def _request(self, session: SupervisedSession, observation: Observation) -> ResumeRequest:
        # _decide has already established that a recognition exists.
        recognition = observation.recognition
        if recognition is None:  # pragma: no cover - unreachable via _decide
            raise ValueError("cannot build a resume request without a recognition")
        episode = self.store.get_episode(session.retry_episode_key)
        timed = timed_retry_allowed(self.config, recognition)
        return ResumeRequest(
            now=observation.at,
            config=self.config,
            selected=True,
            selected_ref=session.ref,
            live_ref=observation.ref,
            selected_identity=session.identity,
            live_identity=observation.identity,
            classification=observation.classification,
            recognition=recognition,
            quota=observation.quota,
            attempts=(
                self.store.attempts_for(capacity_idempotency_key(session.ref, session.identity))
                if recognition.state is SessionState.CAPACITY_BLOCKED
                else episode.attempts
                if timed and episode
                else max(
                    self.store.attempts_for(session.pending_key) if session.pending_key else 0,
                    session.attempts_since_success,
                )
            ),
            actioned_fingerprints=self.store.already_actioned()
            - self._repeatable_actions(session, recognition.state),
            timed_retry=timed,
            retry_state_valid=self.store.retry_state_valid,
            reset_anchored=not timed or episode is not None,
            limit_seen=session.limit_seen,
        )

    def _repeatable_actions(
        self, session: SupervisedSession, state: SessionState
    ) -> frozenset[str]:
        """Verified actions that a later interruption may need once more.

        A second limit can end in a reset prompt that looks exactly like the
        first. A verified resume clears ``limit_seen``, so once it is set again
        a limit was observed since. An armed wait keeps it set and stays spent.
        The record keeps its attempts, so identical prompts share one budget.
        """
        capacity_key = capacity_idempotency_key(session.ref, session.identity)
        return frozenset(
            record.key
            for record in self.store.records.values()
            if record.state is ActionState.VERIFIED
            and (
                record.key == capacity_key
                if state is SessionState.CAPACITY_BLOCKED
                else state is SessionState.READY_TO_RESUME
                and session.limit_seen
                and record.result == "resumed"
                and record.attempts < self.config.max_resume_attempts
            )
        )

    def _record_state(
        self, session: SupervisedSession, observation: Observation, decision: Decision
    ) -> None:
        self._remember_observation(session, observation)
        previous = session.state
        if observation.identity is None:
            session.state = SessionState.PROCESS_GONE
        elif _unsupported_environment(observation.classification):
            session.state = SessionState.UNSUPPORTED
        elif observation.recognition is None:
            # Something other than a recognisable agent holds the foreground -
            # a shell, an editor, contradictory evidence. The previous agent
            # state no longer describes this tab.
            session.state = SessionState.UNKNOWN
        else:
            session.state = observation.recognition.state
            if observation.identity == session.identity and session.state in _LIMIT_STATES:
                session.limit_seen = True
            session.reset_at = observation.recognition.reset_at
            session.last_fingerprint = observation.recognition.screen_fingerprint
        session.last_reason = decision.reason
        session.next_check_at = decision.retry_at
        session.quota = observation.quota

        if session.state is not previous:
            self.log.info(
                "state_change",
                provider=session.provider_name,
                session=session.ref.key(),
                previous=previous.value,
                new=session.state.value,
                reset=session.reset_at,
                reason=decision.reason,
                screen=session.last_fingerprint,
            )

    # -- acting ------------------------------------------------------------

    @staticmethod
    def _remember_observation(session: SupervisedSession, observation: Observation) -> None:
        """Keep display evidence only; never retain the screen or process environment."""
        session.observed_at = observation.at
        session.quota = observation.quota
        recognition = observation.recognition
        session.observed_state = recognition.state.value if recognition else "unrecognized"
        session.matched_ids = tuple(recognition.matched_ids) if recognition else ()
        session.approval_blocker = (
            "process-identity-changed"
            if observation.identity != session.identity
            else ""
            if observation.classification.automatable
            else observation.unusable_reason
        )
        session.approval_exact = bool(recognition and recognition.approval_prompt)
        session.approval_fingerprint = recognition.approval_fingerprint if recognition else ""
        session.approval_layout = recognition.approval_layout if recognition else ""
        session.approval_shape = recognition.approval_shape if recognition else ""
        session.approval_footer = recognition.approval_footer if recognition else ""
        session.approval_danger = recognition.approval_danger if recognition else ""
        # The answered box is forgotten only once a real read shows no
        # permission prompt; a failed read or a redraw in progress is not that.
        if (
            observation.screen_read
            and recognition is not None
            and recognition.state is not SessionState.APPROVAL_PENDING
        ):
            session.approved_fingerprint = ""
            session.approved_at = None
            session.approval_resent = False
            session.approval_stuck = False
            # A box beside conflicting text keeps that text's state.
            if not recognition.approval_prompt:
                session.approval_reported = ("", "")
        if (
            observation.screen_read
            and recognition is not None
            and not recognition.keep_model_fingerprint
        ):
            session.kept_model_fingerprint = ""
            session.kept_model_at = None
            session.keep_model_stuck = False
        if (
            observation.screen_read
            and recognition is not None
            and recognition.screen_fingerprint != session.declined_fingerprint
        ):
            session.declined_fingerprint = ""
        # The next capacity error is a new one with its own initial wait.
        if (
            observation.screen_read
            and recognition is not None
            and recognition.state is not SessionState.CAPACITY_BLOCKED
        ):
            session.capacity_first_seen = None

    def act(
        self, session: SupervisedSession, observation: Observation, decision: Decision
    ) -> Decision:
        """Send the resume input, after revalidating everything from scratch.

        The decision handed in is treated as a *proposal*. Between observing and
        acting the agent may have exited, the tab may have been reused, or the
        prompt may have changed; all of that is re-read here, and any drift
        cancels the action.
        """
        fresh = self._anchor_reset(session, self.observe(session.ref))
        self._remember_observation(session, fresh)
        recheck = self._decide(session, fresh)
        if not recheck.allowed:
            self.log.warning(
                "resume_cancelled_on_revalidation",
                provider=session.provider_name,
                session=session.ref.key(),
                reason=recheck.reason,
                planned=decision.reason,
                process=session.describe_process(),
                episode=session.retry_episode_key,
                attempt=self._retry_attempt(session),
            )
            return Decision(allowed=False, reason=f"revalidation-failed:{recheck.reason}")
        if recheck.idempotency_key != decision.idempotency_key:
            # The screen changed under us: this is a different prompt now.
            self.log.warning(
                "resume_cancelled_prompt_changed",
                provider=session.provider_name,
                session=session.ref.key(),
                process=session.describe_process(),
                episode=session.retry_episode_key,
                attempt=self._retry_attempt(session),
            )
            return Decision(allowed=False, reason="revalidation-failed:prompt-changed")

        action = recheck.action
        if action is None:  # pragma: no cover - the gate guarantees one
            return Decision(allowed=False, reason="revalidation-failed:no-action")

        key = recheck.idempotency_key
        capacity = fresh.recognition is not None and fresh.recognition.capacity_prompt
        episode = self._timed_episode(session, fresh.recognition)
        # Trials are bounded by their episode, not by the budget of other sends.
        timed = (
            episode is not None
            and fresh.recognition is not None
            and timed_retry_allowed(self.config, fresh.recognition)
        )
        if episode is not None:
            key = f"{episode.key}-{episode.attempts + 1}"
        session.pending_key = key
        # Persist the intent before sending. If the process dies here, the
        # restart sees PLANNED and refuses rather than typing a second time.
        if episode is not None:
            episode, _ = self.store.plan_episode_attempt(
                episode.key,
                key,
                provider=session.provider_name,
                session=session.ref.key(),
                process=session.describe_process(),
            )
        else:
            self.store.plan(
                key,
                provider=session.provider_name,
                session=session.ref.key(),
                process=session.describe_process(),
            )
        final = self._final_recheck(session, key, recheck, episode is not None)
        if not final.allowed:
            if episode is not None:
                episode = self.store.release_unsent_episode_attempt(
                    episode.key, key, result=final.reason
                )
                self._schedule_retry(session, episode, self.now_fn())
            else:
                self.store.mark(key, ActionState.FAILED, result=final.reason)
            self.log.warning(
                "resume_cancelled_on_revalidation",
                provider=session.provider_name,
                session=session.ref.key(),
                process=session.describe_process(),
                episode=session.retry_episode_key,
                attempt=self._retry_attempt(session),
                reason=final.reason,
            )
            return Decision(allowed=False, reason=f"revalidation-failed:{final.reason}")
        try:
            self.terminal.send_text(session.ref, action.keystrokes())
        except TerminalError as exc:
            # A transport failure is an attempted send, not proof that no
            # bytes landed. Spend it rather than minting unlimited retries; an
            # episode already spent its own when it reserved the attempt.
            if not timed:
                session.attempts_since_success += 1
            if episode is None:
                self.store.records[key].attempts += 1
            self.store.mark(key, ActionState.FAILED, result=f"send-failed:{type(exc).__name__}")
            session.state = (
                SessionState.CAPACITY_BLOCKED if capacity else SessionState.LIMIT_BLOCKED
            )
            self.log.error(
                "resume_send_failed",
                provider=session.provider_name,
                session=session.ref.key(),
                error=type(exc).__name__,
                process=session.describe_process(),
                episode=episode.key if episode else "",
                attempt=self._attempt_label(episode, key),
            )
            self._back_off(session, key, fresh.at)
            return Decision(allowed=False, reason="send-failed")

        self.store.mark(key, ActionState.SENT)
        session.run_action_key = key
        session.run_action_kind = "capacity" if capacity else "budget"
        self.activity.resume_attempts += 1
        if not timed:
            session.attempts_since_success += 1
        session.state = SessionState.CONTINUE_SENT
        session.verify_after = fresh.at + timedelta(
            seconds=min(self.verify_delay, 1) if episode or capacity else self.verify_delay
        )
        self.log.info(
            "resume_sent",
            provider=session.provider_name,
            session=session.ref.key(),
            process=session.describe_process(),
            action=action.kind.value,
            authorization=recheck.authorization.value,
            attempt=self._retry_attempt(session) if episode else self.store.attempts_for(key),
            episode=episode.key if episode else "",
            screen=fresh.recognition.screen_fingerprint if fresh.recognition else "",
            action_type=session.run_action_kind,
            patterns=_patterns_version(session),
        )
        return Decision(allowed=True, reason="resume-sent", action=action, idempotency_key=key)

    def _final_recheck(
        self, session: SupervisedSession, key: str, proposal: Decision, reserved: bool
    ) -> Decision:
        """Revalidate after durable writes; the last external read is identity.

        D-Bus cannot atomically compare a screen and send text. Minimize that
        unavoidable boundary: perform no persistence between this check and send.
        """
        fresh = self._anchor_reset(session, self.observe(session.ref))
        self._remember_observation(session, fresh)
        if fresh.recognition is None:
            return Decision(False, fresh.unusable_reason if fresh.unread else "process-gone")
        request = self._request(session, fresh)
        episode = self.store.get_episode(session.retry_episode_key)
        if reserved and episode is not None and episode.next_retry_at:
            due = datetime.fromisoformat(episode.next_retry_at)
            if fresh.at < due:
                return Decision(False, "retry-not-due", retry_at=due)
        # This is verification of our reserved attempt, not a request for a
        # second one. Other persisted action keys remain vetoes.
        request = replace(
            request,
            attempts=max(0, request.attempts - 1) if reserved else request.attempts,
            actioned_fingerprints=request.actioned_fingerprints - {key},
        )
        final = evaluate(request)
        if not final.allowed:
            return final
        if final.idempotency_key != proposal.idempotency_key or final.action != proposal.action:
            return Decision(False, "prompt-changed")
        drift = self._live_process_drift(session)
        if drift:
            return Decision(False, drift)
        return final

    def _live_process_drift(self, session: SupervisedSession) -> str:
        """Re-read the foreground process last; name any drift, or return ''."""
        try:
            live = self.inspector.inspect(self.terminal.foreground_pid(session.ref))
        except TerminalError, OSError:
            live = None
        if live is None or live.identity != session.identity:
            return "process-identity-changed"
        classification = classify(live)
        if (
            not classification.automatable
            or classification.process_class.value.lower() != session.provider_name
        ):
            return "process-classification-changed"
        return ""

    def action_in_flight(self, session: SupervisedSession) -> bool:
        """A sent or planned resume has no settled result yet.

        ``pending_key`` outlives a failed or cancelled attempt, so only an
        unsettled record or a pending verification counts. The deadline alone
        is not enough: a clock jump clears it while the record stays unsettled.
        """
        pending = self.store.records.get(session.pending_key)
        return session.verify_after is not None or (pending is not None and not pending.is_settled)

    # -- the whip ----------------------------------------------------------

    def whip(
        self,
        messages: Iterator[tuple[int, str]],
        *,
        others: Iterable[tuple[SessionRef, ProcessIdentity, str]] = (),
    ) -> dict[str, WhipOutcome]:
        """Offer one reminder to every Claude/Codex tab, watched or not.

        A whip crack is one operator keypress and one message per tab. Each tab
        is revalidated from scratch, and only a plain working screen with the
        provider's own composer visibly empty is typed into, so the reminder can
        never finish a draft, answer a menu or resume a limit. A tab that is
        merely busy for now - a draft, a prompt, spent quota, an action in
        flight - keeps its message in memory (:meth:`deliver_queued_whips`)
        for up to :data:`WHIP_QUEUE_SECONDS`. ``others`` are unwatched agent
        tabs bound to the identity discovery saw at the crack.
        The foreground process is re-read last, directly before ``sendText``.

        Returns the outcome for every tab key.
        """
        targets = self._broadcast_targets(others)
        results: dict[str, WhipOutcome] = {}
        for key, session in targets:
            reason, background = self._whip_check(session)
            phrase: int | None = None
            if not reason or reason in WHIP_DEFERRABLE:
                picked = next(messages, None)
                if picked is None:
                    reason = "no-message-left"
                elif reason:
                    phrase, text = picked
                    self.whip_queue[key] = QueuedWhip(
                        session=session,
                        phrase=phrase,
                        text=text,
                        queued_at=self.monotonic_fn(),
                        waiting_for=reason,
                    )
                    reason = f"queued:{reason}"
                else:
                    phrase, text = picked
                    self.whip_queue.pop(key, None)
                    reason = self._whip_send(session, _whip_text(text, background=background))
            kept = reason == "delivered" or reason.startswith("queued:")
            results[key] = WhipOutcome(reason, phrase if kept else None)
            self._log_whip(session, key, reason, phrase)
        return results

    def deliver_queued_whips(self) -> dict[str, WhipOutcome]:
        """Type each waiting reminder once its tab can take it.

        Called by the dashboard after a scan, only while it holds input control
        and is not paused. Every attempt runs the whole whip gate again; a tab
        that is still busy keeps waiting silently, anything else (another
        process, observe mode, expiry) drops the reminder.
        """
        results: dict[str, WhipOutcome] = {}
        now = self.monotonic_fn()
        for key, entry in list(self.whip_queue.items()):
            if now - entry.queued_at > WHIP_QUEUE_SECONDS:
                reason = "queue-expired"
            else:
                reason, background = self._whip_check(entry.session)
                if reason in WHIP_DEFERRABLE:
                    continue
                if not reason:
                    reason = self._whip_send(
                        entry.session, _whip_text(entry.text, background=background)
                    )
            del self.whip_queue[key]
            results[key] = WhipOutcome(reason, entry.phrase if reason == "delivered" else None)
            self._log_whip(entry.session, key, reason, entry.phrase, queued=True)
        return results

    def _log_whip(
        self,
        session: SupervisedSession,
        key: str,
        reason: str,
        phrase: int | None,
        *,
        queued: bool = False,
    ) -> None:
        # The phrase index, never its text: prompt text is not logged.
        event = (
            "whip_delivered"
            if reason == "delivered"
            else "whip_queued"
            if reason.startswith("queued:")
            else "whip_skipped"
        )
        self.log.info(
            event,
            provider=session.provider_name,
            session=key,
            process=session.describe_process(),
            phrase="-" if phrase is None else phrase,
            reason="delivered-after-wait" if queued and reason == "delivered" else reason,
        )

    def _whip_send(self, session: SupervisedSession, text: str) -> str:
        if not text or not text.isascii() or not text.isprintable():
            return "unsafe-text"
        drift = self._live_process_drift(session)
        if drift:
            return drift
        try:
            self.terminal.send_text(session.ref, whip_keystrokes(text))
        except TerminalError as exc:
            return f"send-failed:{type(exc).__name__}"
        return "delivered"

    def _whip_check(self, session: SupervisedSession) -> tuple[str, bool]:
        """The refusal reason (empty when deliverable) and the background-agents flag."""
        reason = self._whip_refusal(session)
        return reason, self._whip_background

    def _whip_refusal(self, session: SupervisedSession) -> str:
        """Everything but the final process re-read, which ``_whip_send`` does last."""
        self._whip_background = False
        if not self.config.mode.may_send_input:
            return "observe-mode"
        if self.action_in_flight(session):
            return "action-in-flight"
        observation = self.observe(session.ref)
        if observation.identity is None or observation.identity != session.identity:
            return "process-identity-changed"
        # Automatable already excludes SSH, multiplexers, containers and any
        # conflicting signal; an automatable agent always has a recognition.
        classification = observation.classification
        recognition = observation.recognition
        if not classification.automatable or recognition is None:
            return observation.unusable_reason
        if recognition.matches or recognition.state is not SessionState.ACTIVE:
            return "prompt-on-screen"
        if not recognition.composer_empty:
            return "composer-not-empty"
        self._whip_background = recognition.background_agents
        # A limit banner that scrolled away does not mean usage came back; a
        # turn submitted into spent quota only earns a fresh limit prompt.
        if observation.quota.availability is Availability.EXHAUSTED:
            return "quota-exhausted"
        return ""

    # -- hibernate -----------------------------------------------------------

    def hibernate(
        self, *, others: Iterable[tuple[SessionRef, ProcessIdentity, str]] = ()
    ) -> dict[str, str]:
        """Tell every Claude/Codex tab, watched or not, to stop work now.

        The operator's ``p`` key, pressed before the laptop hibernates. Unlike
        the whip it ignores quota, drafts, work in flight and pause: a working
        agent gets the message queued, a draft gets it appended. It still types
        only into a revalidated Claude/Codex process bound to the identity seen
        now, never in observe mode, and never into a screen that could not be
        read or shows a numbered menu or permission box, where Enter would pick
        an item instead of sending text (such an agent is already waiting).
        The foreground process is re-read last, directly before ``sendText``.

        Returns the outcome per tab key: ``delivered`` or the refusal reason.
        """
        results: dict[str, str] = {}
        for key, session in self._broadcast_targets(others):
            reason = self._hibernate_refusal(session)
            if not reason:
                reason = self._whip_send(session, HIBERNATE_MESSAGE)
            results[key] = reason
            self.log.info(
                "hibernate_sent" if reason == "delivered" else "hibernate_skipped",
                provider=session.provider_name,
                session=key,
                process=session.describe_process(),
                reason=reason,
            )
        return results

    def _broadcast_targets(
        self, others: Iterable[tuple[SessionRef, ProcessIdentity, str]]
    ) -> list[tuple[str, SupervisedSession]]:
        targets = list(self.sessions.items())
        for ref, identity, provider in others:
            if ref.key() not in self.sessions:
                targets.append(
                    (
                        ref.key(),
                        SupervisedSession(ref=ref, identity=identity, provider_name=provider),
                    )
                )
        return targets

    def _hibernate_refusal(self, session: SupervisedSession) -> str:
        """Everything but the final process re-read, which ``_whip_send`` does last."""
        if not self.config.mode.may_send_input:
            return "observe-mode"
        observation = self.observe(session.ref)
        if observation.identity is None or observation.identity != session.identity:
            return "process-identity-changed"
        classification = observation.classification
        recognition = observation.recognition
        if not classification.automatable or recognition is None:
            return observation.unusable_reason
        if recognition.approval_prompt or recognition.state is SessionState.APPROVAL_PENDING:
            return "menu-on-screen"
        # In memory only, never logged: a numbered menu row with its cursor.
        # The whole window: a cursor row above a cut-off tail is no permission.
        lines = self._read_screen(session.ref, WHOLE_WINDOW_ROWS)
        if not lines:
            return "screen-unreadable"
        if any(MENU_CURSOR.search(line) for line in lines):
            return "menu-on-screen"
        return ""

    # -- auto-yes ------------------------------------------------------------

    def approve_pending(self) -> dict[str, str]:
        """Answer every exact permission prompt the last scan saw; auto-yes only.

        Called by the dashboard after a scan while its auto-yes toggle is on,
        never by :meth:`tick`. A session qualifies when its last observation
        was an exact tested permission menu and that box was not answered already;
        :meth:`approve` then revalidates it from scratch. Returns the outcome
        per session it tried.

        An answered box that is still on screen :data:`APPROVAL_RECHECK_SECONDS`
        later, unchanged, is taken as an Enter that did not land. Claude is
        answered once more through the same gate; Codex is reported as
        ``unanswered-no-resend`` and left alone because a delayed second Enter
        could land on its next modal. If the Claude box outlives its retry, the
        scan reports ``unanswered-after-resend`` once and leaves it to the operator.
        """
        # Ask mode promises a confirmation per action, so auto-yes is a
        # full-auto switch. A busy session stays with its operator; offering it
        # on every scan would only log the same refusal repeatedly.
        if self.config.mode is not Mode.AUTO:
            return {}
        now = self.monotonic_fn()
        outcomes: dict[str, str] = {}
        for key, session in list(self.sessions.items()):
            if outcomes:
                self.between_steps()
            if not (
                session.approval_exact
                and session.approval_fingerprint
                and session.verify_after is None
            ):
                continue
            if session.approval_fingerprint != session.approved_fingerprint or _resend_due(
                session, now
            ):
                outcomes[key] = self.approve(key, session.approval_fingerprint)
            elif (
                session.provider_name == "codex"
                and not session.approval_stuck
                and _settled(session, now)
            ):
                session.approval_stuck = True
                outcomes[key] = "unanswered-no-resend"
                self.log.info(
                    "approval_refused",
                    provider=session.provider_name,
                    session=key,
                    process=session.describe_process(),
                    screen=session.approval_fingerprint,
                    reason=outcomes[key],
                    patterns=_patterns_version(session),
                )
            elif session.approval_resent and not session.approval_stuck and _settled(session, now):
                session.approval_stuck = True
                outcomes[key] = "unanswered-after-resend"
                self.log.info(
                    "approval_refused",
                    provider=session.provider_name,
                    session=key,
                    process=session.describe_process(),
                    screen=session.approval_fingerprint,
                    reason=outcomes[key],
                    patterns=_patterns_version(session),
                )
        return outcomes

    def report_approval_status(self, *, auto_yes: bool, paused: bool, input_control: bool) -> None:
        """Explain pending approvals without polling, authorizing or typing.

        Emit only changed metadata, including a clearing observation. The cached
        reason is presentation evidence, never an alternative input gate.
        """
        for session in self.sessions.values():
            pending = session.observed_state == "APPROVAL_PENDING"
            reason = self._approval_status_reason(session, auto_yes, paused, input_control)
            context = (
                pending,
                session.approval_exact,
                auto_yes,
                self.config.mode.value,
                paused,
                input_control,
                reason,
                session.approval_layout,
                session.approval_danger,
            )
            session.approval_status = reason
            if not pending and not session.approval_context:
                continue
            if context == session.approval_context:
                continue
            session.approval_context = context if pending else ()
            self.log.info(
                "approval_status",
                provider=session.provider_name,
                session=session.ref.key(),
                process=session.describe_process(),
                pending=pending,
                exact=session.approval_exact,
                auto_yes=auto_yes,
                mode=self.config.mode.value,
                paused=paused,
                input_control=input_control,
                reason=reason,
                **(
                    {
                        "layout": session.approval_layout or "unknown",
                        "shape": session.approval_shape or "-",
                        **({"footer": session.approval_footer} if session.approval_footer else {}),
                    }
                    if reason == "unsupported-permission-layout"
                    else {"danger": session.approval_danger}
                    if reason == "dangerous-command"
                    else {}
                ),
            )

    def _approval_status_reason(
        self, session: SupervisedSession, auto_yes: bool, paused: bool, input_control: bool
    ) -> str:
        if session.observed_state != "APPROVAL_PENDING":
            return "no-pending-approval"
        if session.approval_blocker:
            return session.approval_blocker
        if session.approval_danger:
            return "dangerous-command"
        if not session.approval_exact:
            return "unsupported-permission-layout"
        if session.matched_ids != (f"{session.provider_name}/tool-approval",):
            return "conflicting-permission-context"
        if not auto_yes:
            return "auto-yes-off"
        if self.config.mode is not Mode.AUTO:
            return "observe-mode" if self.config.mode is Mode.OBSERVE else "ask-mode-confirms-each"
        if paused:
            return "dashboard-paused"
        if not input_control:
            return "no-input-control"
        if self.action_in_flight(session):
            return "action-in-flight"
        if session.approval_stuck:
            return "unanswered-manual-required"
        if session.approved_fingerprint == session.approval_fingerprint:
            return "answered-awaiting-transition"
        return "eligible-on-next-scan"

    def approve(self, key: str, expected_fingerprint: str) -> str:
        """Answer the selected one-turn item on one exact permission prompt.

        Reached only through the operator's auto-yes toggle, never from a
        tick: nothing here is persisted, and a refusal is final. The only
        repeat is the single re-sent Enter described below.
        ``expected_fingerprint`` is the permission box the last scan saw; a
        different box on screen now - a new command, an edited one - is
        refused, and the same box is answered once until it leaves the screen.
        Only an exact tested permission menu with the cursor on its one-turn
        choice qualifies, so an option that changes provider settings can never be reached. The
        session is revalidated from scratch and the foreground process is
        re-read last, directly before ``sendText``.

        The identical box once more, when it outlived its first Enter by
        :data:`APPROVAL_RECHECK_SECONDS`, is the one exception to answering a
        box once; that second Enter returns ``"resent"``.

        Returns ``"approved"``, ``"resent"`` or the refusal reason.
        """
        session = self.sessions.get(key)
        reason = (
            "no-session"
            if session is None
            else self._approval_refusal(session, expected_fingerprint)
        )
        if session is not None and not reason:
            reason = self._live_process_drift(session)
            if not reason:
                try:
                    self.terminal.send_text(session.ref, APPROVE_KEYSTROKES)
                except TerminalError as exc:
                    reason = f"send-failed:{type(exc).__name__}"
                    # The Enter may have landed all the same. The box counts as
                    # answered and is the operator's now; this is its report.
                    session.approved_fingerprint = expected_fingerprint
                    session.approved_at = None
                    session.approval_stuck = True
                else:
                    resend = expected_fingerprint == session.approved_fingerprint
                    session.approved_fingerprint = expected_fingerprint
                    session.approved_at = self.monotonic_fn()
                    session.approval_resent = resend
                    session.approval_stuck = False
                    reason = "resent" if resend else "approved"
                    if resend:
                        self.activity.approval_resends += 1
                    else:
                        self.activity.approvals += 1
        sent = reason in {"approved", "resent"}
        if session is not None:
            refusal = ("", "") if sent else (expected_fingerprint, reason)
            if not sent and refusal == session.approval_reported:
                return reason
            session.approval_reported = refusal
        # Identifiers and the box fingerprint only; never the command itself.
        self.log.info(
            "approval_sent" if sent else "approval_refused",
            provider=session.provider_name if session else "-",
            session=key,
            process=session.describe_process() if session else "-",
            screen=expected_fingerprint or "-",
            reason=reason,
            patterns=_patterns_version(session) if session else "-",
        )
        return reason

    def _approval_refusal(self, session: SupervisedSession, expected: str) -> str:
        """Everything but the final process re-read, which ``approve`` does last."""
        if not self.config.mode.may_send_input:
            return "observe-mode"
        if self.config.mode is not Mode.AUTO:
            return "ask-mode-confirms-each"
        if session.provider_name not in {"claude", "codex"}:
            return "unsupported-provider"
        if self.action_in_flight(session):
            return "action-in-flight"
        if not expected:
            return "no-exact-approval-prompt"
        if expected == session.approved_fingerprint and not _resend_due(
            session, self.monotonic_fn()
        ):
            return "already-approved"
        observation = self.observe(session.ref)
        self._remember_observation(session, observation)
        if observation.identity is None or observation.identity != session.identity:
            return "process-identity-changed"
        classification = observation.classification
        recognition = observation.recognition
        if not classification.automatable or recognition is None:
            return observation.unusable_reason
        # The permission prompt alone: a limit, paid offer or wait menu on the
        # same screen is a screen that was not understood.
        if (
            recognition.state is not SessionState.APPROVAL_PENDING
            or recognition.matched_ids != (f"{session.provider_name}/tool-approval",)
            or not recognition.approval_prompt
        ):
            return "no-exact-approval-prompt"
        if recognition.approval_fingerprint != expected:
            return "prompt-changed"
        return ""

    # -- keeping the current model ----------------------------------------

    def _keep_model(self, session: SupervisedSession, observation: Observation) -> Decision:
        """Choose "Keep current model" on Codex's exact model-switch dialog.

        Full-auto only, behind ``allow_keep_current_model``. The adapter only
        reports the dialog when its cursor is on the switch and item 2 is
        exactly "Keep current model", so Down-then-Enter reaches nothing else.
        Each appearance gets one keypress; a dialog still there after
        :data:`APPROVAL_RECHECK_SECONDS` is left to the operator, because a
        delayed second keypress could land in whatever Codex draws next.
        Identity, dialog and foreground process are re-read before sending.
        """
        recognition = observation.recognition
        expected = recognition.keep_model_fingerprint if recognition else ""
        refusal = self._keep_model_refusal(session, observation, expected)
        if refusal:
            return Decision(allowed=False, reason=refusal)
        fresh = self.observe(session.ref)
        self._remember_observation(session, fresh)
        if fresh.identity is None or fresh.identity != session.identity:
            reason = "process-identity-changed"
        elif not fresh.classification.automatable or fresh.recognition is None:
            reason = fresh.unusable_reason
        elif fresh.recognition.keep_model_fingerprint != expected:
            reason = "prompt-changed"
        else:
            reason = self._live_process_drift(session)
        if not reason:
            try:
                self.terminal.send_text(session.ref, KEEP_MODEL_KEYSTROKES)
            except TerminalError as exc:
                reason = f"send-failed:{type(exc).__name__}"
                # The keys may have landed all the same: never press them twice.
                session.kept_model_fingerprint = expected
                session.kept_model_at = None
                session.keep_model_stuck = True
        if reason:
            self.log.warning(
                "model_keep_refused",
                provider=session.provider_name,
                session=session.ref.key(),
                process=session.describe_process(),
                screen=expected,
                reason=reason,
            )
            return Decision(allowed=False, reason=f"revalidation-failed:{reason}")
        session.kept_model_fingerprint = expected
        session.kept_model_at = self.monotonic_fn()
        session.keep_model_stuck = False
        # Identifiers and the dialog fingerprint only; never the model names.
        self.log.info(
            "model_kept",
            provider=session.provider_name,
            session=session.ref.key(),
            process=session.describe_process(),
            screen=expected,
            reason="model-kept",
        )
        return Decision(allowed=True, reason="model-kept")

    def _keep_model_refusal(
        self, session: SupervisedSession, observation: Observation, expected: str
    ) -> str:
        if not self.config.mode.may_send_input:
            return "observe-mode"
        if self.config.mode is not Mode.AUTO:
            return "keep-model-requires-full-auto"
        if not self.config.policy.allow_keep_current_model:
            return "keep-model-disabled"
        if session.provider_name != "codex":
            return "unsupported-provider"
        if observation.identity is None or observation.identity != session.identity:
            return "process-identity-changed"
        if not observation.classification.automatable:
            return observation.unusable_reason
        if self.action_in_flight(session):
            return "action-in-flight"
        if expected and expected == session.kept_model_fingerprint:
            settled = (
                session.kept_model_at is not None
                and self.monotonic_fn() - session.kept_model_at >= APPROVAL_RECHECK_SECONDS
            )
            if session.keep_model_stuck or settled:
                session.keep_model_stuck = True
                return "keep-model-unanswered"
            return "keep-model-awaiting-transition"
        return ""

    # -- verification ------------------------------------------------------

    def _verify(self, session: SupervisedSession, now: datetime) -> Decision:
        """Decide whether the input actually did anything.

        Sending is not succeeding: the prompt has to go away.
        """
        session.verify_after = None
        key = session.pending_key
        # Taken before the screen is anchored: another banner moves the session
        # to another episode, but the attempt stays with the one that sent it.
        episode = self._episode_awaiting(key)
        observation = self._anchor_reset(session, self.observe(session.ref, now=now))
        self._remember_observation(session, observation)

        if self.config.mode is Mode.OBSERVE:
            # The input lock has been released. Do not overwrite retry state
            # another controller might now own; verify on reacquiring it.
            return Decision(allowed=False, reason="observe-mode")

        if observation.unread and observation.identity == session.identity:
            # A screen nobody read shows neither recovery nor failure. Look
            # again; the action stays in flight until a real read settles it.
            session.retry_active_since = None
            session.verify_after = now + timedelta(seconds=RETRY_ACTIVITY_CONFIRM_SECONDS)
            session.state = SessionState.VERIFYING
            return Decision(allowed=False, reason="verifying", retry_at=session.verify_after)

        if observation.recognition is None or observation.identity != session.identity:
            # The agent is gone. That is not a failure of the keystroke, but it
            # is certainly not a verified resume either.
            self.store.mark(key, ActionState.FAILED, result="process-gone")
            self.log.warning(
                "resume_verification_failed",
                provider=session.provider_name,
                reason="process-gone",
                session=session.ref.key(),
                process=session.describe_process(),
                episode=episode.key if episode else "",
                attempt=self._attempt_label(episode, key),
            )
            session.state = SessionState.PROCESS_GONE
            # One failed process read looks the same. If the same agent is back
            # on the next scan, its spent attempt must neither block the
            # episode for good nor be repeated at once.
            self._back_off(session, key, now)
            return Decision(allowed=False, reason="verify:process-gone")

        armed_self_resume = any(
            match.pattern.kind is PromptKind.SELF_HEALING
            for match in observation.recognition.matches
        )
        # An agent that asks to run a tool is past its limit and working.
        resumed = armed_self_resume or observation.recognition.state in {
            SessionState.ACTIVE,
            SessionState.LIMIT_WARNING,
            SessionState.APPROVAL_PENDING,
        }
        capacity = key.startswith("capacity-")
        if episode is not None or capacity:
            confirmed = self._retry_activity_confirmed(session, observation)
            if resumed and _recovery_progress(observation.recognition) and not confirmed:
                session.verify_after = now + timedelta(seconds=RETRY_ACTIVITY_CONFIRM_SECONDS)
                session.state = SessionState.VERIFYING
                return Decision(allowed=False, reason="verifying", retry_at=session.verify_after)
            resumed = resumed and confirmed
        if resumed:
            result = (
                "capacity-recovered"
                if capacity
                else "armed-provider-wait"
                if armed_self_resume
                else "resumed"
            )
            self.store.mark(key, ActionState.VERIFIED, result=result)
            if key and session.run_action_key == key:
                if capacity:
                    self.activity.capacity_recoveries += 1
                elif armed_self_resume:
                    self.activity.waits_armed += 1
                else:
                    self.activity.budget_restarts += 1
                session.run_action_key = ""
                session.run_action_kind = ""
            session.state = (
                SessionState.WAITING_FOR_RESET
                if armed_self_resume
                else observation.recognition.state
            )
            session.pending_key = ""
            session.attempts_since_success = 0
            # A resume consumes the limit it answered; an armed wait has not
            # resumed anything and the limit still stands.
            session.limit_seen = armed_self_resume
            self.log.info(
                "resume_verified",
                provider=session.provider_name,
                session=session.ref.key(),
                result=result,
                process=session.describe_process(),
                episode=episode.key if episode else "",
                attempt=self._attempt_label(episode, key),
            )
            if episode is not None:
                session.retry_episode_key = episode.key
            if episode is not None or not session.retry_episode_key:
                self._finish_episode(session)
            else:
                # Another action's success is no recovery of a timed retry that
                # is still open; that one needs its own two working observations.
                session.next_check_at = None
            reason = (
                "capacity-recovery-verified"
                if capacity
                else "verify:armed-provider-wait"
                if armed_self_resume
                else "resume-verified"
            )
            return Decision(allowed=True, reason=reason)

        self.store.mark(key, ActionState.FAILED, result="still-blocked")
        session.run_action_key = ""
        session.run_action_kind = ""
        session.state = observation.recognition.state
        self._back_off(session, key, now)
        self.log.warning(
            "resume_not_verified",
            provider=session.provider_name,
            session=session.ref.key(),
            attempt=self._attempt_label(episode, key),
            state=session.state.value,
            retry_at=session.next_check_at,
            next_retry_at=session.next_check_at,
            process=session.describe_process(),
            episode=episode.key if episode else "",
        )
        return Decision(
            allowed=False, reason="verify:still-blocked", retry_at=session.next_check_at
        )

    def _back_off(self, session: SupervisedSession, key: str, now: datetime) -> None:
        """Wait before the next attempt; a wall-clock deadline like every retry."""
        episode = self._episode_awaiting(key)
        if episode is not None:
            self._schedule_retry(session, episode, now)
        else:
            delay = self.config.retry_delay(self.store.attempts_for(key))
            session.next_check_at = now + timedelta(seconds=delay)

    def _episode_awaiting(self, key: str) -> RetryEpisode | None:
        """The episode that reserved this action and has not settled it yet."""
        return next(
            (item for item in self.store.episodes.values() if key and item.pending_key == key),
            None,
        )

    def _attempt_label(self, episode: RetryEpisode | None, key: str) -> str | int:
        if episode is None:
            return self.store.attempts_for(key)
        return f"{episode.attempts}/{len(self.config.retry_schedule)}"

    def _schedule_retry(
        self, session: SupervisedSession, episode: RetryEpisode, now: datetime
    ) -> None:
        """Release the episode's settled attempt and set when the next is due."""
        budget = len(self.config.retry_schedule)
        if episode.attempts >= budget:
            self.store.update_episode(episode.key, exhausted=True, pending_key="", next_retry_at="")
            session.next_check_at = None
            self.log.warning(
                "resume_gave_up",
                provider=session.provider_name,
                session=session.ref.key(),
                process=session.describe_process(),
                episode=episode.key,
                attempt=f"{episode.attempts}/{budget}",
            )
            return
        delay = self.config.retry_schedule[episode.attempts]
        due = now + timedelta(seconds=delay)
        self.store.update_episode(episode.key, pending_key="", next_retry_at=due.isoformat())
        session.next_check_at = due
        self.log.info(
            "resume_retry_scheduled",
            provider=session.provider_name,
            session=session.ref.key(),
            process=session.describe_process(),
            episode=episode.key,
            attempt=f"{episode.attempts + 1}/{budget}",
            due_at=due,
            delay=delay,
        )

    # -- rediscovery -------------------------------------------------------

    def prune_and_rebind(self) -> None:
        """Drop selections whose session or process no longer exists.

        Called on every rescan. Konsole restarts, tabs close and agents get
        restarted; a selection that no longer refers to a live identity must
        disappear rather than linger and be matched against something new. One
        failed D-Bus call also hides a tab from a listing, so a missing tab
        loses its selection only once its bound process is gone. Until then
        every action still revalidates the tab itself.
        """
        try:
            live = {session.ref.key() for session in self.terminal.list_sessions_brief()}
        except TerminalError:
            self.log.warning("rediscovery_failed", adapter=self.terminal.name)
            return
        self.between_steps()
        # Observers can hold an older snapshot than the input controller.
        # Pruning saves the entire store, so even housekeeping could erase
        # another watcher's durable action intent and spent retry budget.
        if self.config.mode is not Mode.OBSERVE:
            self.store.prune_episodes(now=self.now_fn())
        for key, session in list(self.sessions.items()):
            if key in live:
                continue
            if self.inspector.identify(session.identity.pid) != session.identity:
                self.log.info(
                    "session_disappeared",
                    provider=session.provider_name,
                    session=key,
                )
                del self.sessions[key]


@dataclass(frozen=True, slots=True)
class WhipOutcome:
    """What one whip crack did in one session."""

    reason: str
    #: The phrase typed there; ``None`` unless it was delivered.
    phrase: int | None = None

    @property
    def delivered(self) -> bool:
        return self.reason == "delivered"

    @property
    def queued(self) -> bool:
        return self.reason.startswith("queued:")


#: How long a skipped tab keeps its reminder waiting for a free composer.
WHIP_QUEUE_SECONDS: Final = 15 * 60
#: Refusals that only mean "not now": the tab keeps its reminder.
WHIP_DEFERRABLE: Final = frozenset(
    {
        "composer-not-empty",
        "prompt-on-screen",
        "quota-exhausted",
        "action-in-flight",
        "screen-unreadable",
    }
)
#: What the operator's ``p`` key types into every agent tab, verbatim
#: (maintainer request 2026-12-08), before the laptop hibernates.
HIBERNATE_MESSAGE: Final = (
    "stop the work, stop the background worker, i must hibernate. do this now!"
)
#: A selection menu's cursor row, as Claude (U+276F) and Codex (U+203A) draw
#: it before ``1.``, optionally inside a box border. Enter there picks an item.
MENU_CURSOR: Final = re.compile("^\\s*[\u2502\u2503|]?\\s*[\u276f\u203a\u25b6>]\\s*\\d+[.)]\\s")
#: Appended when Claude visibly runs background agents beside its main thread.
WHIP_BACKGROUND_SUFFIX: Final = " Pass this on to your background agents as well."


@dataclass(slots=True)
class QueuedWhip:
    """A reminder waiting for its tab; in memory only, never persisted."""

    session: SupervisedSession
    phrase: int
    text: str
    queued_at: float
    waiting_for: str


def _whip_text(text: str, *, background: bool) -> str:
    return text + WHIP_BACKGROUND_SUFFIX if background else text


#: Enter on the visibly selected "1. Yes": the one-time approval.
APPROVE_KEYSTROKES = "\r"
#: Down from the switch (item 1) to "Keep current model" (item 2), then Enter.
KEEP_MODEL_KEYSTROKES: Final = ResumeAction(kind=ActionKind.ARROW_DOWN_THEN_ENTER).keystrokes()


#: The banner matches whose rows carry a timed-retry episode's printed reset.
_RESET_HINT_IDS = frozenset().union(
    *(adapter.reset_hint_ids for adapter in provider_registry.all_adapters())
)


def _dates_new_limit(window: QuotaWindow, observation: Observation, old_reset: datetime) -> bool:
    """Whether a window matching a new banner's clock may also supply its day.

    A leftover window can show the same clock a day too early, which would type
    before the printed reset. So the sample and the window must both be later
    than the replaced limit's reset, and the window must be the kind the banner
    names (Codex names none). When the clock's next pass is within reach of a
    five-hour window, the banner may mean that one, so the old window is no proof.
    """
    sampled, resets_at = observation.quota.observed_at, window.resets_at
    return (
        observation.recognition is not None
        and observation.recognition.blocked_scopes <= {window.scope, "usage"}
        and sampled is not None
        and sampled > old_reset
        and resets_at is not None
        and resets_at.replace(second=0, microsecond=0) > old_reset
        and observation.at - resets_at <= _WINDOW_DATE_MAX_AGE
    )


def _recovery_progress(recognition: Recognition) -> bool:
    """Positive working output or an exact one-turn tool request shows progress."""
    # The danger veto decides who answers the box, not whether the agent works.
    exact_box = recognition.approval_prompt or bool(recognition.approval_danger)
    if recognition.provider == "claude":
        return (recognition.state is SessionState.ACTIVE and recognition.active_evidence) or (
            recognition.state is SessionState.APPROVAL_PENDING
            and exact_box
            and recognition.matched_ids == ("claude/tool-approval",)
            and not recognition.vetoes
        )
    return recognition.provider == "codex" and (
        (
            recognition.state in {SessionState.ACTIVE, SessionState.LIMIT_WARNING}
            and recognition.active_evidence
        )
        or (
            recognition.state is SessionState.APPROVAL_PENDING
            and exact_box
            and recognition.matched_ids == ("codex/tool-approval",)
            and not recognition.vetoes
        )
    )


def _patterns_version(session: SupervisedSession) -> str:
    """The pattern table behind a logged decision (vision DANGER 11)."""
    adapter = provider_registry.by_name(session.provider_name)
    return adapter.patterns_version if adapter else "-"


def _settled(session: SupervisedSession, now: float) -> bool:
    """The last Enter on the answered box is at least the settle delay old."""
    return session.approved_at is not None and now - session.approved_at >= APPROVAL_RECHECK_SECONDS


def _resend_due(session: SupervisedSession, now: float) -> bool:
    """A Claude box may have its one extra Enter; Codex never does."""
    return (
        session.provider_name == "claude"
        and bool(session.approved_fingerprint)
        and not session.approval_resent
        and _settled(session, now)
    )


def whip_keystrokes(text: str) -> str:
    """A reminder as one bracketed paste plus Enter, like typed continuation."""
    return ResumeAction(kind=ActionKind.TEXT_THEN_ENTER, text=text).keystrokes()
