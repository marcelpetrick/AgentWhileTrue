# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Provider-agnostic prompt recognition.

A recognizer turns a bounded window of displayed text into a
:class:`Recognition`: which known patterns matched, what state that implies,
which limit windows are involved, when the limit is expected to reset, and what
action - if any - the pattern says would resume the session.

Two rules from the vision are structural here:

* a single regex match never authorises input, so an action is only ever
  *proposed*; the policy gate in :mod:`agent_while_true.policy` decides;
* unknown layouts produce no action at all rather than a guessed one.
"""

import enum
import re
from abc import ABC, abstractmethod
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from agent_while_true.logging_setup import fingerprint
from agent_while_true.providers.timeparse import parse_reset
from agent_while_true.states import SessionState

#: How many of the most recent displayed lines count as "live". Text above this
#: is treated as scrolled-away history and cannot trigger anything, which is the
#: cheap half of the defence against acting on an old banner (DANGER 3).
DEFAULT_LIVE_LINES = 30

# Codex detects very fast character streams as unbracketed paste bursts. An
# Enter arriving in the following 120 ms is deliberately inserted as a newline
# instead of submitting the composer. Marking typed continuation text as an
# explicit bracketed paste makes Codex clear that suppression window before it
# receives the final Enter, while keeping the whole action in one revalidated
# terminal write.
BRACKETED_PASTE_START = "\x1b[200~"
BRACKETED_PASTE_END = "\x1b[201~"


class PromptKind(enum.StrEnum):
    """What a matched pattern means."""

    LIMIT_WARNING = "LIMIT_WARNING"
    LIMIT_BLOCKED = "LIMIT_BLOCKED"
    #: Temporary model service capacity, not an exhausted account budget.
    CAPACITY_BLOCKED = "CAPACITY_BLOCKED"
    READY_TO_RESUME = "READY_TO_RESUME"
    #: The provider says it will resume itself. Claude Code has done this by
    #: default since 2.1.234, and a supervisor that also presses Enter would be
    #: racing it.
    SELF_HEALING = "SELF_HEALING"
    #: The provider will *not* resume itself - the reset is far out, or the
    #: session was backgrounded. This is the gap the supervisor exists to fill.
    WILL_NOT_SELF_RESUME = "WILL_NOT_SELF_RESUME"
    PAID_ACTION_REQUIRED = "PAID_ACTION_REQUIRED"
    MODEL_DOWNGRADE_OFFER = "MODEL_DOWNGRADE_OFFER"
    #: The agent asks its operator to approve a tool call. Never a resume
    #: prompt and never answered automatically; only an operator keypress on
    #: the exact tested shape may answer it (``Supervisor.approve``).
    APPROVAL_REQUESTED = "APPROVAL_REQUESTED"


class ActionKind(enum.StrEnum):
    """The mechanical form of a resume action."""

    #: Press Enter. Used only where the provider displays an explicit
    #: "press enter to continue" affordance.
    ENTER = "ENTER"
    #: Type text, then press Enter. Strictly more dangerous, because if the
    #: foreground process changed the text lands in a shell.
    TEXT_THEN_ENTER = "TEXT_THEN_ENTER"
    #: Move from a visibly selected first menu item to the exact safe second
    #: item and confirm it. Used only to arm Claude's own automatic wait.
    ARROW_DOWN_THEN_ENTER = "ARROW_DOWN_THEN_ENTER"


@dataclass(frozen=True, slots=True)
class ResumeAction:
    """What a pattern says would resume the session."""

    kind: ActionKind
    text: str = ""
    #: Name of the :class:`~agent_while_true.config.Policy` flag that must be true
    #: before this action may run unattended. ``None`` means the general
    #: ``resume_after_reset`` policy is enough.
    requires_policy: str | None = None

    def keystrokes(self) -> str:
        """The exact bytes to hand to the terminal adapter."""
        if self.kind is ActionKind.ENTER:
            return "\r"
        if self.kind is ActionKind.ARROW_DOWN_THEN_ENTER:
            return "\x1b[B\r"
        return f"{BRACKETED_PASTE_START}{self.text}{BRACKETED_PASTE_END}\r"


@dataclass(frozen=True, slots=True)
class PromptPattern:
    """One versioned, testable description of a provider prompt.

    ``all_of`` must *all* appear inside the live window for the pattern to
    match, which is how a pattern can require an anchor as well as a headline
    and so avoid firing on a passing mention.
    """

    id: str
    provider: str
    kind: PromptKind
    all_of: tuple[re.Pattern[str], ...]
    #: Which limit window this pattern is about ("session", "weekly", "opus",
    #: "credits", ...). Used so that a five-hour reset cannot unblock a session
    #: whose weekly limit is still exhausted (vision section 25).
    scope: str = "unknown"
    action: ResumeAction | None = None
    #: Free-text note kept for `doctor` and for future pattern archaeology.
    note: str = ""
    #: Provider version this pattern was verified against.
    verified_against: str = ""

    def match(self, windows: tuple[str, ...]) -> bool:
        """Match if every anchor is found in at least one window rendering.

        Several renderings are offered because a terminal soft-wraps long lines:
        "…so this task will not\nresume on its own" is one provider sentence but
        two screen lines, and a pattern that only ever saw the line-joined form
        would miss exactly the prompts that matter most.
        """
        return all(any(pattern.search(window) for window in windows) for pattern in self.all_of)


@dataclass(frozen=True, slots=True)
class PromptMatch:
    """A pattern that matched, with just enough text to parse a reset time.

    ``line`` is the screen line that triggered the match and ``context`` adds the
    line after it, because a soft wrap can push the reset time onto the
    continuation line. Nothing wider than this is retained, and neither field is
    ever logged or persisted.
    """

    pattern: PromptPattern
    line: str
    context: str = ""

    @property
    def id(self) -> str:
        return self.pattern.id


@dataclass(frozen=True, slots=True)
class Recognition:
    """The full reading of one screen.

    Carries no terminal text beyond the single matched line, which is used only
    for reset-time parsing and is never logged or persisted.
    """

    provider: str
    state: SessionState
    matches: tuple[PromptMatch, ...] = field(default_factory=tuple)
    reset_at: datetime | None = None
    screen_fingerprint: str = ""
    blocked_scopes: frozenset[str] = frozenset()
    vetoes: tuple[str, ...] = ()
    #: An adapter-validated exact prompt shape eligible for bounded Codex trials.
    retry_prompt: bool = False
    #: Exact capacity error plus a fully validated empty Codex composer.
    capacity_prompt: bool = False
    active_evidence: bool = False
    input_ready: bool = True
    #: The provider's own composer is on screen and visibly empty. Anything
    #: typed and submitted there lands as a fresh message rather than finishing
    #: a draft or answering a menu. Unknown layouts leave it False.
    composer_empty: bool = False
    #: An exact provider-tested one-turn tool-permission menu with the cursor
    #: visibly on its first affirmative item. Every other shape leaves it False.
    approval_prompt: bool = False
    #: The provider visibly runs background agents beside its main thread
    #: (Claude's agent panel or its stop-background-agents hint). Display and
    #: whip wording only; never a permission or a resume signal.
    background_agents: bool = False
    #: Fingerprint of that permission box alone, so an operator's approval
    #: binds to the prompt they saw rather than to a spinner redrawing above.
    approval_fingerprint: str = ""
    #: The first permission-frame check a screen failed (``footer``,
    #: ``yes-cursor``, ``box-top``, ...), or empty. A stage name, never screen
    #: text: it only tells the operator which part of a missed layout to capture.
    approval_layout: str = ""
    #: The refused box's text-free row structure (``approval_shape``), or empty.
    approval_shape: str = ""
    #: A footer-stage refusal's hint words (``approval_footer``), or empty.
    approval_footer: str = ""
    #: The danger rule an otherwise exact permission box matched (``privilege``,
    #: ``git-force-push``, ``command-cut-off``, ...), or empty. Such a box is
    #: never an ``approval_prompt``: it is left to the operator. A rule id,
    #: never the command text.
    approval_danger: str = ""
    #: Fingerprint of an exact tested model-switch dialog whose cursor sits on
    #: the switch, with "Keep current model" as its next item. Only that item
    #: may be chosen; empty for every other screen.
    keep_model_fingerprint: str = ""

    @property
    def matched_ids(self) -> tuple[str, ...]:
        return tuple(match.id for match in self.matches)

    @property
    def action(self) -> ResumeAction | None:
        """The proposed action, if exactly one pattern proposes one.

        Ambiguity is not resolved by preference order: two patterns proposing
        different actions means the screen was not understood.
        """
        if not self.input_ready:
            return None
        actions = [match.pattern.action for match in self.matches if match.pattern.action]
        unique = {(action.kind, action.text) for action in actions}
        if len(unique) != 1:
            return None
        return actions[0]


#: Providers render their banners with typographic punctuation, and which
#: characters they use changes between builds: Codex 0.155 writes the usage
#: banner with U+2019 where 0.154 wrote an ASCII apostrophe. A pattern is about
#: the words, so fold the characters that differ only in typography before any
#: comparison rather than spelling every variant into every pattern.
_TYPOGRAPHY = str.maketrans(
    {
        "\u2018": "'",
        "\u2019": "'",
        "\u201b": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u00a0": " ",
        "\u202f": " ",
        "\u2009": " ",
    }
)


def normalise_typography(text: str) -> str:
    """Fold typographic punctuation onto the ASCII the patterns are written in."""
    return text.translate(_TYPOGRAPHY)


#: A row that ends in a clock, and one that starts with the clock's AM/PM. Read
#: alone the first is a valid 24-hour time, twelve hours early for "3:36" / "PM.".
_OPEN_CLOCK = re.compile(r"\b\d{1,2}[:.]\d{2}\s*$")
_LEADING_MERIDIEM = re.compile(r"^\s*[AP]M\b", re.IGNORECASE)


def _with_meridiem(text: str, following: list[str]) -> str:
    """Append the next row when a soft wrap split a clock from its AM/PM."""
    if following and _OPEN_CLOCK.search(text) and _LEADING_MERIDIEM.match(following[0]):
        return f"{text.rstrip()} {following[0].strip()}"
    return text


def _matched_text(lines: list[str], pattern: PromptPattern) -> tuple[str, str]:
    """Return the triggering line and that line joined with its successor."""
    for index in range(len(lines) - 1, -1, -1):
        line = lines[index]
        if any(candidate.search(normalise_typography(line)) for candidate in pattern.all_of):
            successor = lines[index + 1] if index + 1 < len(lines) else ""
            context = f"{line.rstrip()} {successor.strip()}".strip()
            return (
                _with_meridiem(line, lines[index + 1 :]),
                _with_meridiem(context, lines[index + 2 :]),
            )
    # A phrase soft-wrapped across two rows (Codex 0.173 wraps "... or try" /
    # "again at 3:37 AM.") matched only the joined window; report the joined
    # pair so the evidence still carries its text.
    for index in range(len(lines) - 2, -1, -1):
        joined = f"{lines[index].rstrip()} {lines[index + 1].strip()}".strip()
        if any(candidate.search(normalise_typography(joined)) for candidate in pattern.all_of):
            joined = _with_meridiem(joined, lines[index + 2 :])
            return joined, joined
    return "", ""


def _windows(lines: list[str]) -> tuple[str, ...]:
    """Render the live screen the two ways a pattern may need to see it.

    The first keeps line structure; the second undoes soft wrapping by joining
    every line with a single space, so a sentence broken across a wrap is still
    one string. Both are folded onto ASCII punctuation first.
    """
    folded = [normalise_typography(line) for line in lines]
    return ("\n".join(folded), " ".join(line.strip() for line in folded))


class ProviderAdapter(ABC):
    """Recognises one provider's prompts."""

    #: Provider identifier, e.g. ``"claude"``.
    name: str = "abstract"
    #: Bumped whenever the pattern table changes, so logs say which table
    #: produced a decision (vision DANGER 11).
    patterns_version: str = "0"
    #: Provider CLI versions these patterns were actually read against, oldest
    #: first. A provider that has moved past the newest of them may have
    #: reworded a banner, and a reworded banner is not a loud failure: the
    #: recognizer simply stops understanding the screen. `doctor` compares the
    #: installed version against this so that silence gets announced.
    verified_versions: tuple[str, ...] = ()
    #: The provider prints a bare reset clock only for a same-day reset and a
    #: full date otherwise, so a bare clock already past has passed today.
    undated_reset_is_same_day: bool = False
    #: Pattern ids whose rows print the reset that ends the wait. The supervisor
    #: anchors a timed retry to these, and only these.
    reset_hint_ids: frozenset[str] = frozenset()

    def undated_reset_horizon(self, matched_ids: Iterable[str]) -> timedelta | None:
        """How far ahead a bare reset clock on this screen can lie, if bounded.

        A passed bare clock rolls to tomorrow unless that would put it beyond
        this horizon; then it has passed. ``None`` keeps the roll-forward.
        """
        del matched_ids
        return None

    @property
    @abstractmethod
    def patterns(self) -> tuple[PromptPattern, ...]:
        """The pattern table for this provider."""

    @abstractmethod
    def executable_names(self) -> frozenset[str]:
        """Executable basenames that identify this provider."""

    def recognise(
        self,
        lines: list[str],
        *,
        now: datetime,
        live_lines: int = DEFAULT_LIVE_LINES,
    ) -> Recognition:
        """Read a bounded screen window into a :class:`Recognition`."""
        live = lines[-live_lines:]
        windows = _windows(live)
        matches = []
        for pattern in self.patterns:
            if not pattern.match(windows):
                continue
            line, context = _matched_text(live, pattern)
            matches.append(PromptMatch(pattern=pattern, line=line, context=context))
        matched = tuple(matches)
        return Recognition(
            provider=self.name,
            state=self._derive_state(matched),
            matches=matched,
            reset_at=self._derive_reset(
                matched,
                now=now,
                same_day=self.undated_reset_is_same_day,
                horizon=self.undated_reset_horizon(match.id for match in matched),
            ),
            screen_fingerprint=fingerprint(live),
            blocked_scopes=frozenset(
                match.pattern.scope
                for match in matched
                if match.pattern.kind is PromptKind.LIMIT_BLOCKED
            ),
            vetoes=self._derive_vetoes(matched),
        )

    @staticmethod
    def _derive_state(matches: tuple[PromptMatch, ...]) -> SessionState:
        kinds = {match.pattern.kind for match in matches}
        if PromptKind.READY_TO_RESUME in kinds:
            return SessionState.READY_TO_RESUME
        if PromptKind.LIMIT_BLOCKED in kinds:
            return SessionState.LIMIT_BLOCKED
        if PromptKind.CAPACITY_BLOCKED in kinds:
            return SessionState.CAPACITY_BLOCKED
        if PromptKind.WILL_NOT_SELF_RESUME in kinds:
            return SessionState.WAITING_FOR_RESET
        if PromptKind.APPROVAL_REQUESTED in kinds:
            return SessionState.APPROVAL_PENDING
        if PromptKind.LIMIT_WARNING in kinds:
            return SessionState.LIMIT_WARNING
        if kinds & {PromptKind.PAID_ACTION_REQUIRED, PromptKind.MODEL_DOWNGRADE_OFFER}:
            # A paid or downgrade prompt on its own is still a blocking prompt;
            # it just has no permitted action.
            return SessionState.LIMIT_BLOCKED
        if PromptKind.SELF_HEALING in kinds:
            return SessionState.WAITING_FOR_RESET
        return SessionState.ACTIVE

    @staticmethod
    def _derive_vetoes(matches: tuple[PromptMatch, ...]) -> tuple[str, ...]:
        vetoes: list[str] = []
        for match in matches:
            if match.pattern.kind is PromptKind.PAID_ACTION_REQUIRED:
                vetoes.append(f"paid-action-required:{match.id}")
            elif match.pattern.kind is PromptKind.MODEL_DOWNGRADE_OFFER:
                vetoes.append(f"model-downgrade-offer:{match.id}")
            elif match.pattern.kind is PromptKind.SELF_HEALING:
                vetoes.append(f"provider-resumes-itself:{match.id}")
        return tuple(vetoes)

    @staticmethod
    def _derive_reset(
        matches: tuple[PromptMatch, ...],
        *,
        now: datetime,
        same_day: bool = False,
        horizon: timedelta | None = None,
    ) -> datetime | None:
        interesting = {
            PromptKind.LIMIT_BLOCKED,
            PromptKind.WILL_NOT_SELF_RESUME,
            PromptKind.LIMIT_WARNING,
        }
        candidates = []
        for match in matches:
            if match.pattern.kind not in interesting:
                continue
            # Prefer the triggering line; fall back to it plus its successor,
            # which is where a soft wrap puts the time.
            parsed = parse_reset(
                match.line, now, same_day=same_day, horizon=horizon
            ) or parse_reset(match.context, now, same_day=same_day, horizon=horizon)
            if parsed is not None:
                candidates.append(parsed)
        # The latest reset wins: if both a five-hour and a weekly limit are on
        # screen, the session is not usable until the later one clears.
        return max(candidates) if candidates else None
