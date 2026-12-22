# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The resume gate.

This module answers exactly one question: *may the supervisor type into this
session right now?* Section 17 of the vision lists the conditions; section 45
states the rule they serve - act only when it is known what process is being
controlled, which session owns it, why it is blocked, when usage returns, what
input the prompt expects, whether policy permits it, and whether it was already
attempted.

Every condition is a separate, named check that returns a refusal reason rather
than a bare ``False``. That shape matters: a refusal that cannot say why is a
refusal nobody can debug, and the log needs the reason more than it needs the
verdict.
"""

import enum
import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from agent_while_true.classify import Classification
from agent_while_true.config import Config, Mode
from agent_while_true.proc import ProcessIdentity
from agent_while_true.providers.base import (
    ActionKind,
    PromptKind,
    Recognition,
    ResumeAction,
)
from agent_while_true.quota import Availability, QuotaSnapshot
from agent_while_true.states import SessionState
from agent_while_true.terminal.base import SessionRef


class Authorization(enum.StrEnum):
    """How strongly the evidence says usage is actually available again."""

    #: The provider itself says so - a fresh quota snapshot reporting available
    #: usage, or the provider's own "usage limit has reset" affordance.
    PROVIDER_CONFIRMED = "PROVIDER_CONFIRMED"
    #: Only a wall-clock reset time plus the grace period has elapsed. A nominal
    #: reset can pass while usage is still unavailable, so this is weaker.
    TIME_ONLY = "TIME_ONLY"
    NONE = "NONE"


@dataclass(frozen=True, slots=True)
class ResumeRequest:
    """Everything the gate is allowed to consider.

    Assembling this explicitly is deliberate: the gate cannot reach out and
    fetch anything, so it cannot accidentally depend on state the caller did not
    revalidate.
    """

    now: datetime
    config: Config
    selected: bool
    selected_ref: SessionRef
    live_ref: SessionRef
    selected_identity: ProcessIdentity
    live_identity: ProcessIdentity | None
    classification: Classification
    recognition: Recognition
    quota: QuotaSnapshot
    attempts: int = 0
    actioned_fingerprints: frozenset[str] = frozenset()
    marked_unsafe: bool = False
    #: Set only for a supervisor-bound persistent timed-retry episode on an
    #: exact Codex or Claude limit composer.
    timed_retry: bool = False
    #: The persisted action records and retry episodes could be read back.
    retry_state_valid: bool = True
    #: The timed retry has a persisted episode anchored at its printed reset.
    #: False when the reset text could not be anchored (an unreadable hint),
    #: which is distinct from a corrupted state file.
    reset_anchored: bool = True
    #: This process was observed blocked by a limit since its last verified
    #: resume. Only the supervisor's own observations can set it.
    limit_seen: bool = False


@dataclass(frozen=True, slots=True)
class Decision:
    """The gate's answer."""

    allowed: bool
    reason: str
    action: ResumeAction | None = None
    authorization: Authorization = Authorization.NONE
    #: True in ask mode: the action is permissible but a human must confirm.
    requires_confirmation: bool = False
    #: When the gate refused only because it is too early, this is the earliest
    #: instant worth re-checking. Lets the loop sleep instead of spinning.
    retry_at: datetime | None = None
    idempotency_key: str = ""


def idempotency_key(request: ResumeRequest) -> str:
    """A key identifying one logical prompt on one process in one session.

    Includes the process start time, so a restarted agent in the same tab and
    the same directory is a different prompt (vision DANGER 18), and the screen
    fingerprint, so one prompt yields at most one action (DANGER 17).
    """
    identity = request.live_identity or request.selected_identity
    if request.recognition.state is SessionState.CAPACITY_BLOCKED:
        return capacity_idempotency_key(request.live_ref, identity)
    material = "|".join(
        (
            request.recognition.provider,
            request.live_ref.key(),
            identity.key(),
            request.recognition.screen_fingerprint,
        )
    )
    return hashlib.sha256(material.encode("utf-8")).hexdigest()[:16]


def capacity_idempotency_key(ref: SessionRef, identity: ProcessIdentity) -> str:
    """A process/session-bound capacity budget, never renewed by screen redraws."""
    material = f"codex|{ref.key()}|{identity.key()}|model-capacity"
    return "capacity-" + hashlib.sha256(material.encode()).hexdigest()[:16]


# -- individual conditions -------------------------------------------------
# Each returns a refusal reason, or None to mean "this condition is satisfied".

_ACTIONABLE_STATES = frozenset(
    {
        SessionState.LIMIT_BLOCKED,
        SessionState.READY_TO_RESUME,
        SessionState.WAITING_FOR_RESET,
        SessionState.CAPACITY_BLOCKED,
    }
)


def _check_selected(request: ResumeRequest) -> str | None:
    if not request.selected:
        return "session-not-selected-by-user"
    return None


def _check_not_unsafe(request: ResumeRequest) -> str | None:
    if request.marked_unsafe:
        return "session-marked-unsafe"
    return None


def _check_same_session(request: ResumeRequest) -> str | None:
    if request.live_ref != request.selected_ref:
        return "konsole-session-changed"
    return None


def _check_same_process(request: ResumeRequest) -> str | None:
    if request.live_identity is None:
        return "process-gone"
    if request.live_identity != request.selected_identity:
        # PID reuse, or the agent exited and something else took the foreground.
        return "process-identity-changed"
    return None


def _check_is_agent(request: ResumeRequest) -> str | None:
    classification = request.classification
    if not classification.automatable:
        return f"not-automatable:{classification.blocker or classification.confidence.value}"
    return None


def _check_provider_matches(request: ResumeRequest) -> str | None:
    expected = request.classification.process_class.value.lower()
    if request.recognition.provider != expected:
        return "provider-mismatch"
    return None


def _check_recognised_prompt(request: ResumeRequest) -> str | None:
    if request.recognition.state not in _ACTIONABLE_STATES:
        return f"no-recognised-blocking-prompt:{request.recognition.state.value}"
    return None


def _check_ready_follows_limit(request: ResumeRequest) -> str | None:
    """The reset affordance answers a limit; without one it answers nothing.

    "Usage limit has reset - press enter to continue" is authoritative only
    about a limit this process was actually blocked on. On 2026-09-18 an
    unrelated live Claude session went READY_TO_RESUME with fresh AVAILABLE
    quota and no limit ever observed, so this refuses outright rather than
    letting the quota sample authorise the Enter in the affordance's place.
    Claude's own limit banner in the same turn as the affordance is that limit
    too: a restarted watcher never saw the block happen, but the provider still
    states it above the affordance it answers.
    """
    recognition = request.recognition
    if (
        recognition.state is SessionState.READY_TO_RESUME
        and not request.limit_seen
        and not recognition.blocked_scopes
    ):
        return "ready-without-preceding-limit"
    return None


def _check_capacity(request: ResumeRequest) -> str | None:
    if request.recognition.state is not SessionState.CAPACITY_BLOCKED:
        return None
    recognition = request.recognition
    action = recognition.action
    if not (
        recognition.provider == "codex"
        and recognition.capacity_prompt
        and recognition.matched_ids == ("codex/model-capacity",)
        and recognition.composer_empty
        and recognition.input_ready
        and recognition.reset_at is None
        and action is not None
        and action.kind is ActionKind.TEXT_THEN_ENTER
        and action.text == "continue"
        and action.requires_policy == "allow_codex_capacity_retry"
        and not request.timed_retry
    ):
        return "unsupported-capacity-prompt"
    if request.config.mode is not Mode.AUTO:
        return "capacity-requires-full-auto"
    if request.quota.is_stale(request.now):
        return "quota-stale"
    if request.quota.availability is not Availability.AVAILABLE:
        return "capacity-requires-available-quota"
    return None


def _check_no_veto(request: ResumeRequest) -> str | None:
    vetoes = request.recognition.vetoes
    action = request.recognition.action
    if action is not None and action.kind is ActionKind.ARROW_DOWN_THEN_ENTER:
        # The exact menu action selects item 2. Item 3's paid upgrade and the
        # "/upgrade or /usage-credits" line the banner prints above the menu are
        # therefore not ambiguous: arrow-down-then-Enter cannot reach either,
        # and both were observed refusing this menu on 2026-09-20. Every other
        # veto still is - a spend limit, a reset credit, a downgrade offer and a
        # wait Claude already armed all stay unconditional.
        vetoes = tuple(
            veto
            for veto in vetoes
            if veto
            not in {
                "paid-action-required:claude/upgrade-plan-offer",
                "paid-action-required:claude/usage-credits-offer",
            }
        )
    if (
        request.recognition.provider == "claude"
        and request.recognition.retry_prompt
        and action is not None
        and action.kind is ActionKind.TEXT_THEN_ENTER
        and "claude/limit-composer" in request.recognition.matched_ids
    ):
        # Claude's window-limit banner carries a passive "/upgrade or
        # /usage-credits" hint. Typing a message into the composer cannot run
        # either command; every other veto stays unconditional.
        vetoes = tuple(
            veto for veto in vetoes if veto != "paid-action-required:claude/usage-credits-offer"
        )
    if (
        request.recognition.provider == "codex"
        and action is not None
        and action.kind is ActionKind.TEXT_THEN_ENTER
        and {
            "codex/limit-usage",
            "codex/try-again-at",
            "codex/purchase-offer",
        }.issubset(request.recognition.matched_ids)
    ):
        # Current Codex appends upgrade and credit links to its ordinary usage
        # limit banner. The proposed action types only into the composer; it
        # cannot activate either paid path. Suppress only that advertisement's
        # veto for this exact tested prompt. Out-of-credit, reset-credit,
        # downgrade, and every other veto remain unconditional.
        vetoes = tuple(
            veto for veto in vetoes if veto != "paid-action-required:codex/purchase-offer"
        )
    if vetoes:
        return vetoes[0]
    return None


def _check_policy_allows_resume(request: ResumeRequest) -> str | None:
    if not request.config.policy.resume_after_reset:
        return "policy-disallows-resume"
    return None


def _check_action_exists(request: ResumeRequest) -> str | None:
    if request.recognition.action is None:
        # Either no pattern proposed one, or two proposed different ones. Both
        # mean the screen was not understood well enough to type into it.
        return "no-unambiguous-action-for-prompt"
    return None


def _check_action_policy(request: ResumeRequest) -> str | None:
    action = request.recognition.action
    if action is None or action.requires_policy is None:
        return None
    if not getattr(request.config.policy, action.requires_policy, False):
        return f"action-requires-policy:{action.requires_policy}"
    return None


def _check_codex_limit_prompt(request: ResumeRequest) -> str | None:
    if (
        request.recognition.provider == "codex"
        and request.recognition.state is SessionState.LIMIT_BLOCKED
        and not request.recognition.retry_prompt
    ):
        return "unsupported-codex-limit-prompt"
    return None


def timed_retry_allowed(config: Config, recognition: Recognition) -> bool:
    """Whether an exact limit composer may get bounded trials after its reset.

    Full-auto only, with the provider's own switch: Codex stays an explicit
    opt-in, Claude follows ``allow_claude_timed_resume``. The adapter must have
    validated the exact screen and anchored a printed reset.
    """
    switch = {
        "codex": config.policy.allow_codex_auto_resume,
        "claude": config.policy.allow_claude_timed_resume,
    }.get(recognition.provider, False)
    return (
        config.mode is Mode.AUTO
        and switch
        and recognition.retry_prompt
        and recognition.reset_at is not None
    )


def _check_action_history(request: ResumeRequest) -> str | None:
    """Without readable records, nothing says this action was not already sent."""
    if not request.retry_state_valid:
        return "retry-state-unreadable"
    return None


def _check_not_already_actioned(request: ResumeRequest) -> str | None:
    if idempotency_key(request) in request.actioned_fingerprints:
        return "already-actioned"
    return None


def _check_attempts(request: ResumeRequest) -> str | None:
    if request.timed_retry and not timed_retry_allowed(request.config, request.recognition):
        return "invalid-timed-retry-prompt"
    if request.timed_retry and not request.reset_anchored:
        return "reset-not-anchored"
    budget = (
        len(request.config.retry_schedule)
        if request.timed_retry
        else request.config.max_resume_attempts
    )
    if request.attempts >= budget:
        return "max-resume-attempts-reached"
    return None


def _check_no_other_limit(request: ResumeRequest) -> str | None:
    """A reset of one window must not resume a session another window blocks."""
    action = request.recognition.action
    if action is not None and action.kind is ActionKind.ARROW_DOWN_THEN_ENTER:
        return None
    still_exhausted = request.quota.exhausted_scopes
    if not still_exhausted:
        return None
    if request.quota.is_stale(request.now):
        # Stale data cannot clear a limit either way; handled by the
        # authorization check, which will not reach PROVIDER_CONFIRMED.
        return None
    if _expired_codex_windows(request):
        return None
    return f"other-limit-still-exhausted:{','.join(sorted(still_exhausted))}"


def _expired_codex_windows(request: ResumeRequest) -> bool:
    """A pre-reset exhaustion sample is not a later contradictory limit."""
    reset = request.recognition.reset_at
    exhausted = [window for window in request.quota.windows if window.exhausted]
    return bool(
        request.timed_retry
        and reset is not None
        and exhausted
        and request.quota.observed_at is not None
        and request.quota.observed_at <= reset
        and all(
            window.resets_at is not None and window.resets_at <= request.now for window in exhausted
        )
    )


_CONDITIONS: tuple[Callable[[ResumeRequest], str | None], ...] = (
    _check_selected,
    _check_not_unsafe,
    _check_same_session,
    _check_same_process,
    _check_is_agent,
    _check_provider_matches,
    _check_recognised_prompt,
    _check_capacity,
    _check_ready_follows_limit,
    _check_no_veto,
    _check_policy_allows_resume,
    _check_action_exists,
    _check_action_policy,
    _check_codex_limit_prompt,
    _check_action_history,
    _check_not_already_actioned,
    _check_attempts,
    _check_no_other_limit,
)


# -- authorization ---------------------------------------------------------


def _provider_states_limit(request: ResumeRequest) -> bool:
    """True when the screen carries the provider's own limit banner.

    A usage gauge cannot be relied on to say "spent". Claude's status line caps
    the five-hour figure at 99 %, the limit that actually fires is sometimes a
    window the gauge does not report at all - one 2026-09-20 session was cut off
    at 62 % - and the gauge stops refreshing the moment the session parks on a
    blocking prompt, so the sample goes stale exactly when it is needed. The
    banner has none of those problems: it is the provider stating, first-hand
    and about this session, that usage is gone right now, and the same rule that
    lets "usage limit has reset" outrank a clock applies here in reverse.

    The menu carries a ``LIMIT_BLOCKED`` kind of its own, so only banner
    patterns - the ones that propose no action - count as the statement. A menu
    whose banner has scrolled away still fails closed.
    """
    return any(
        match.pattern.kind is PromptKind.LIMIT_BLOCKED and match.pattern.action is None
        for match in request.recognition.matches
    )


def _resume_at(request: ResumeRequest) -> datetime | None:
    """When the relevant limit is expected to clear, plus the grace period.

    Provider state is preferred over the reset time printed in the terminal, and
    the later of the two wins when both are known - a nominal reset that has
    passed is not proof that usage returned (vision section 24).
    """
    candidates = [
        moment
        for moment in (request.quota.next_reset, request.recognition.reset_at)
        if moment is not None
    ]
    if not candidates:
        return None
    return max(candidates) + timedelta(seconds=request.config.reset_grace)


def authorization_for(request: ResumeRequest) -> tuple[Authorization, datetime | None]:
    """Grade the evidence that usage is available again.

    Returns the grade and, when the answer is "not yet", the instant at which it
    is worth asking again.
    """
    quota = request.quota
    fresh = not quota.is_stale(request.now)
    action = request.recognition.action

    # Arming Claude's own wait is intentionally done while the provider says
    # the session limit is exhausted. It is not a claim that usage returned.
    if action is not None and action.kind is ActionKind.ARROW_DOWN_THEN_ENTER:
        if fresh and quota.availability is Availability.EXHAUSTED:
            return Authorization.PROVIDER_CONFIRMED, None
        if _provider_states_limit(request):
            return Authorization.PROVIDER_CONFIRMED, None
        return Authorization.NONE, None

    # A sample from before the limit was reached must not override the printed
    # reset. For opted-in bounded Codex retries the first schedule delay replaces
    # reset grace; other paths retain their existing grace period.
    # Claude's limit composer is held to its printed reset the same way: a
    # status-line gauge cannot say "available" for a window that has not reset.
    if request.recognition.reset_at is not None and (
        request.recognition.provider == "codex"
        or request.timed_retry
        or "claude/limit-composer" in request.recognition.matched_ids
    ):
        delay = (
            request.config.retry_schedule[0] if request.timed_retry else request.config.reset_grace
        )
        due = request.recognition.reset_at + timedelta(seconds=delay)
        if request.now < due:
            return Authorization.NONE, due

    if fresh and quota.availability is Availability.EXHAUSTED:
        if _expired_codex_windows(request):
            return Authorization.TIME_ONLY, None
        return Authorization.NONE, _resume_at(request)

    # The provider's own "usage limit has reset - press enter to continue" is a
    # first-hand statement that the window reopened, and outranks a clock.
    if request.recognition.state is SessionState.READY_TO_RESUME:
        return Authorization.PROVIDER_CONFIRMED, None

    if fresh and quota.availability is Availability.AVAILABLE:
        return Authorization.PROVIDER_CONFIRMED, None

    if request.timed_retry and request.recognition.reset_at is not None:
        return Authorization.TIME_ONLY, None

    resume_at = _resume_at(request)
    if resume_at is None:
        # No provider state and no reset time: nothing at all says usage
        # returned, so there is nothing to wait for either.
        return Authorization.NONE, None
    if request.now >= resume_at:
        return Authorization.TIME_ONLY, None
    return Authorization.NONE, resume_at


def evaluate(request: ResumeRequest) -> Decision:
    """Run the whole gate.

    The conditions are checked in order and the first refusal wins, so the
    reason reported is the earliest thing that was wrong rather than an
    arbitrary one.
    """
    key = idempotency_key(request)
    authorization, retry_at = authorization_for(request)

    # Every refusal carries `retry_at` when one is known, including refusals
    # that never reach the authorization step. A session blocked by Claude has
    # nothing to type yet - the action only appears with the "press enter to
    # continue" affordance - but the loop still needs to know when to look
    # again, and polling every two seconds for four hours is not that.
    for condition in _CONDITIONS:
        reason = condition(request)
        if reason is not None:
            return Decision(allowed=False, reason=reason, retry_at=retry_at, idempotency_key=key)

    action = request.recognition.action

    if authorization is Authorization.NONE:
        return Decision(
            allowed=False,
            reason="usage-not-confirmed-available",
            action=action,
            authorization=authorization,
            retry_at=retry_at,
            idempotency_key=key,
        )

    mode = request.config.mode
    if mode is Mode.OBSERVE:
        return Decision(
            allowed=False,
            reason="observe-mode",
            action=action,
            authorization=authorization,
            idempotency_key=key,
        )

    if authorization is Authorization.TIME_ONLY and not request.timed_retry:
        # Confirmation by the operator does not establish provider availability.
        return Decision(
            allowed=False,
            reason="provider-confirmation-required",
            action=action,
            authorization=authorization,
            idempotency_key=key,
        )

    return Decision(
        allowed=True,
        reason="all-conditions-met",
        action=action,
        authorization=authorization,
        requires_confirmation=mode is Mode.ASK,
        idempotency_key=key,
    )
