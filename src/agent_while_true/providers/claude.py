# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Claude Code prompt recognition.

Every pattern below was taken from the strings shipped inside the current
Claude Code executable and cross-checked against real prompt captures or the
current provider documentation, rather than being guessed.

The most important entry is not a limit pattern at all: since 2.1.234 Claude
Code resumes itself when the limit resets, and advertises that with
"Continuing automatically when your limit resets". When that is on screen the
supervisor must stand down, because two things pressing Enter at the same
prompt is worse than neither.

The gap the supervisor genuinely fills is the opposite case, which Claude Code
also states explicitly: a reset more than 24 hours out, or a session that was
moved to the background, will *not* resume on its own.
"""

import re
from collections.abc import Iterable
from dataclasses import replace
from datetime import datetime, timedelta
from itertools import groupby
from typing import Final

from agent_while_true.danger import command_danger, path_danger
from agent_while_true.logging_setup import fingerprint
from agent_while_true.providers.base import (
    DEFAULT_LIVE_LINES,
    ActionKind,
    PromptKind,
    PromptMatch,
    PromptPattern,
    ProviderAdapter,
    Recognition,
    ResumeAction,
    normalise_typography,
)
from agent_while_true.states import SessionState

NAME: Final = "claude"
PATTERNS_VERSION: Final = "claude-2.1.x/19"
#: The latest release whose screens and strings were read. Only the newest
#: Claude Code release is supported; older ones are not tracked.
VERIFIED_VERSIONS: Final = ("2.1.341",)
VERIFIED_AGAINST: Final = f"Claude Code {VERIFIED_VERSIONS[-1]}"


#: The rolling session window (five hours) plus an hour of margin for clock
#: rounding: a five-hour banner never prints a reset further ahead than this.
SESSION_WINDOW: Final = timedelta(hours=6)


def _pattern(text: str) -> re.Pattern[str]:
    return re.compile(text, re.IGNORECASE)


#: Claude has worded a spent limit both ways, so either one means blocked.
_LIMIT_VERB = r"(?:hit|reached)"
#: The window limits whose printed reset ends the wait, with the names Claude
#: prints for each. Credit, spend, admin and organisation caps are not windows
#: and never reach the timed path.
_WINDOW_NAMES: Final = {
    # 2.1.341 names the session window "5-hour" and may append a passive
    # "· out of usage credits" after the reset.
    "claude/limit-session": ("session", "5-hour"),
    "claude/limit-weekly": ("weekly",),
    "claude/limit-opus": ("Opus",),
    "claude/limit-sonnet": ("Sonnet",),
    "claude/limit-fast": ("fast",),
    "claude/limit-fable": ("Fable",),
    # "limit" and "usage limit" only: "usage credit limit" is a cap below.
    "claude/limit-generic": ("usage",),
}
_WINDOW_LIMIT_IDS: Final = frozenset(_WINDOW_NAMES)
_WINDOW = "(?:" + "|".join(name for names in _WINDOW_NAMES.values() for name in names) + ")"
_LIMIT_HEADLINE_TEXT = rf"You've {_LIMIT_VERB} your (?:{_WINDOW} )?limit"
#: The wordings read from Claude itself. Another combination is a blocked
#: screen, but only these may lead to a keypress.
_TESTED_HEADLINE_TEXT = rf"You've (?:hit your (?:{_WINDOW} )?|reached your Fable )limit"


#: The reset time in Claude's automatic-wait texts. Zero minutes are dropped
#: ("7pm"), a reset more than a day out gets a date ("Oct 3, 7pm") and one in
#: another year that year too ("Jan 2, 2027, 7pm").
_WAIT_TIME = r"(?:[A-Z][a-z]{2} \d{1,2}, (?:\d{4}, )?)?\d{1,2}(?:[:.]\d{2})?\s?(?:am|pm)"


def _window_limit(pattern_id: str) -> tuple[re.Pattern[str], ...]:
    names = "|".join(_WINDOW_NAMES[pattern_id])
    return (_pattern(rf"You've {_LIMIT_VERB} your (?:{names}) limit"),)


PATTERNS: Final[tuple[PromptPattern, ...]] = (
    PromptPattern(
        id="claude/limit-session",
        provider=NAME,
        kind=PromptKind.LIMIT_BLOCKED,
        scope="session",
        all_of=_window_limit("claude/limit-session"),
        note="Rolling five-hour window exhausted.",
        verified_against=VERIFIED_AGAINST,
    ),
    PromptPattern(
        id="claude/limit-weekly",
        provider=NAME,
        kind=PromptKind.LIMIT_BLOCKED,
        scope="weekly",
        all_of=_window_limit("claude/limit-weekly"),
        note="Seven-day window exhausted; a five-hour reset must not unblock it.",
        verified_against=VERIFIED_AGAINST,
    ),
    PromptPattern(
        id="claude/limit-opus",
        provider=NAME,
        kind=PromptKind.LIMIT_BLOCKED,
        scope="opus",
        all_of=_window_limit("claude/limit-opus"),
        verified_against=VERIFIED_AGAINST,
    ),
    PromptPattern(
        id="claude/limit-sonnet",
        provider=NAME,
        kind=PromptKind.LIMIT_BLOCKED,
        scope="sonnet",
        all_of=_window_limit("claude/limit-sonnet"),
        verified_against=VERIFIED_AGAINST,
    ),
    PromptPattern(
        id="claude/limit-fast",
        provider=NAME,
        kind=PromptKind.LIMIT_BLOCKED,
        scope="fast",
        all_of=_window_limit("claude/limit-fast"),
        verified_against=VERIFIED_AGAINST,
    ),
    PromptPattern(
        id="claude/limit-fable",
        provider=NAME,
        kind=PromptKind.LIMIT_BLOCKED,
        scope="fable",
        all_of=_window_limit("claude/limit-fable"),
        note="The Fable model window; it resets like the weekly window.",
        verified_against=VERIFIED_AGAINST,
    ),
    PromptPattern(
        id="claude/limit-generic",
        provider=NAME,
        kind=PromptKind.LIMIT_BLOCKED,
        scope="session",
        all_of=(_pattern(rf"You've {_LIMIT_VERB} your (?:usage )?limit\b"),),
        note="Claude names no window when the type is unknown; it still resets.",
        verified_against=VERIFIED_AGAINST,
    ),
    PromptPattern(
        id="claude/limit-unknown",
        provider=NAME,
        kind=PromptKind.LIMIT_BLOCKED,
        scope="unknown",
        # A limit kind this table does not know yet. A renamed window must read
        # as blocked, never as a working screen, and never earns a timed trial.
        all_of=(
            _pattern(
                rf"You've {_LIMIT_VERB} your "
                rf"(?!(?:{_WINDOW}|monthly|org's|channel's|team's|individual)\b)[\w'-]+ limit\b"
            ),
        ),
        note="Unknown limit kind: blocked and manual until it is transcribed.",
        verified_against=VERIFIED_AGAINST,
    ),
    PromptPattern(
        id="claude/credits-exhausted",
        provider=NAME,
        kind=PromptKind.PAID_ACTION_REQUIRED,
        scope="credits",
        all_of=(
            _pattern(
                rf"You've {_LIMIT_VERB} your usage credit limit"
                r"|You're out of (?:usage credits|extra usage)"
                r"|Fable 5 requires usage credits|\brequires usage credits\b"
                r"|\b(?:usage credits|extra usage) (?:are|is) required\b"
            ),
        ),
        note="Credits, not a window: no wait ends it. Never automated.",
        verified_against=VERIFIED_AGAINST,
    ),
    PromptPattern(
        id="claude/admin-limit",
        provider=NAME,
        kind=PromptKind.PAID_ACTION_REQUIRED,
        scope="admin",
        all_of=(
            _pattern(
                rf"You've {_LIMIT_VERB} your (?:org's|channel's|team's|individual) "
                r"|Your org is out of usage|Your organization is out of usage credits"
                r"|Your organization's usage credit cap is reached"
                r"|Your seat type doesn't include"
                r"|Your usage allocation has been disabled|Your group's usage limit is set to \$0"
            ),
        ),
        note="An admin's or organisation's cap: only an admin or money lifts it. Never automated.",
        verified_against=VERIFIED_AGAINST,
    ),
    PromptPattern(
        id="claude/limit-banner",
        provider=NAME,
        kind=PromptKind.LIMIT_BLOCKED,
        scope="session",
        all_of=(_pattern(r"Usage limit reached"),),
        note="Generic banner; carries the reset time.",
        verified_against=VERIFIED_AGAINST,
    ),
    PromptPattern(
        id="claude/arm-automatic-wait",
        provider=NAME,
        kind=PromptKind.LIMIT_BLOCKED,
        scope="session",
        all_of=(
            _pattern(
                r"\N{HEAVY RIGHT-POINTING ANGLE QUOTATION MARK ORNAMENT}"
                r"\s*1\.\s*Stop and wait for limit to reset"
            ),
            _pattern(r"2\.\s*Wait here, then continue automatically"),
            _pattern(r"Enter to confirm"),
        ),
        action=ResumeAction(
            kind=ActionKind.ARROW_DOWN_THEN_ENTER,
            requires_policy="allow_claude_auto_wait",
        ),
        note="Exact menu and cursor position required; selects only Claude's own wait mode.",
        verified_against=VERIFIED_AGAINST,
    ),
    PromptPattern(
        id="claude/ready-press-enter",
        provider=NAME,
        kind=PromptKind.READY_TO_RESUME,
        scope="session",
        # Anchored to the whole rendered line. Claude prints this affordance as
        # a line of its own under the assistant marker; the same words inside a
        # sentence - an agent *talking about* the prompt, a quoted doc, a log
        # line - are not the prompt, and one such quote in a live session was
        # recognised as READY_TO_RESUME on 2026-09-18. The gate additionally
        # requires that this process was seen blocked first (policy.py).
        # Claude Code 2.1.341 marks the line with "∷" and drops "press".
        all_of=(
            re.compile(
                r"^\s*(?:[\N{BLACK CIRCLE}\N{PROPORTION}]\s*)?"
                r"Usage limit (?:has reset|reset|available again)"
                r"\s*(?:\N{MIDDLE DOT}\s*)?(?:press )?enter to continue\s*$",
                re.IGNORECASE | re.MULTILINE,
            ),
        ),
        # The provider states the expected input in so many words, so the action
        # is a bare Enter. The literal word "continue" is never typed: at this
        # prompt it would be echoed into the composer rather than accepted.
        action=ResumeAction(kind=ActionKind.ENTER),
        note="The reset headline and affordance must form one whole screen line.",
        verified_against=VERIFIED_AGAINST,
    ),
    PromptPattern(
        id="claude/self-healing",
        provider=NAME,
        kind=PromptKind.SELF_HEALING,
        scope="session",
        all_of=(_pattern(r"[Cc]ontinuing automatically when (?:your limit|it) resets"),),
        note="Claude Code 2.1.234+ resumes itself; the supervisor must stand down.",
        verified_against=VERIFIED_AGAINST,
    ),
    PromptPattern(
        id="claude/self-healing-timed",
        provider=NAME,
        kind=PromptKind.SELF_HEALING,
        scope="session",
        all_of=(
            _pattern(r"(?:Claude Code will continue|continuing) automatically at " + _WAIT_TIME),
        ),
        note="Timed automatic wait is already armed; the supervisor must stand down.",
        verified_against=VERIFIED_AGAINST,
    ),
    PromptPattern(
        id="claude/self-healing-soon",
        provider=NAME,
        kind=PromptKind.SELF_HEALING,
        scope="session",
        all_of=(_pattern(r"(?:Claude Code will continue|continuing) automatically shortly"),),
        note="2.1.278 arms its own wait without naming a time; the supervisor must stand down.",
        verified_against=VERIFIED_AGAINST,
    ),
    PromptPattern(
        id="claude/self-healing-status",
        provider=NAME,
        kind=PromptKind.SELF_HEALING,
        scope="session",
        # The status line of an already-armed wait. Matched separately from the
        # sentence above because the sentence scrolls away while this stays.
        all_of=(_pattern(r"continuing shortly.{0,4}esc to cancel"),),
        note="Status line of an armed 2.1.278 wait.",
        verified_against=VERIFIED_AGAINST,
    ),
    PromptPattern(
        id="claude/will-not-self-resume",
        provider=NAME,
        kind=PromptKind.WILL_NOT_SELF_RESUME,
        scope="session",
        all_of=(_pattern(r"will not resume on its own"),),
        note="Reset more than 24h out, or the session was backgrounded.",
        verified_against=VERIFIED_AGAINST,
    ),
    PromptPattern(
        id="claude/tool-approval",
        provider=NAME,
        kind=PromptKind.APPROVAL_REQUESTED,
        scope="approval",
        # "Do you want to proceed?", "... overwrite <file>?", "... create
        # <file>?" and the like. Both anchors are whole screen lines, so an
        # agent quoting the prompt
        # inside a sentence is not the prompt. Any menu shape counts here: this
        # pattern only names the state. Which shape an operator may answer is
        # decided by _approval_block below.
        all_of=(
            re.compile(r"^\s*Do you want to \S.{0,200}\?\s*$", re.IGNORECASE | re.MULTILINE),
            re.compile(
                r"^\s*(?:\N{HEAVY RIGHT-POINTING ANGLE QUOTATION MARK ORNAMENT}\s*)?1\.\s*Yes\b",
                re.IGNORECASE | re.MULTILINE,
            ),
        ),
        note="Tool permission request. Only exact menus may use operator-enabled auto-yes.",
        verified_against=VERIFIED_AGAINST,
    ),
    PromptPattern(
        id="claude/spend-limit",
        provider=NAME,
        kind=PromptKind.PAID_ACTION_REQUIRED,
        scope="spend",
        all_of=(_pattern(rf"You've {_LIMIT_VERB} your monthly spend limit"),),
        note="Money. Never automated.",
        verified_against=VERIFIED_AGAINST,
    ),
    PromptPattern(
        id="claude/usage-credits-offer",
        provider=NAME,
        kind=PromptKind.PAID_ACTION_REQUIRED,
        scope="credits",
        all_of=(_pattern(r"(?<![\w/])/(?:upgrade|usage-credits|extra-usage)\b"),),
        note="Offers paid continuation. Never automated.",
        verified_against=VERIFIED_AGAINST,
    ),
    PromptPattern(
        id="claude/upgrade-plan-offer",
        provider=NAME,
        kind=PromptKind.PAID_ACTION_REQUIRED,
        scope="credits",
        all_of=(_pattern(r"Upgrade your plan"),),
        note="Interactive paid upgrade choice. Never selected automatically.",
        verified_against=VERIFIED_AGAINST,
    ),
    PromptPattern(
        id="claude/session-limit-reset",
        provider=NAME,
        kind=PromptKind.PAID_ACTION_REQUIRED,
        scope="reset-credit",
        all_of=(_pattern(r"Reset your session limit now"),),
        note="Consumes the provider's limited early-reset affordance. Never automated.",
        verified_against=VERIFIED_AGAINST,
    ),
    PromptPattern(
        id="claude/lower-priority",
        provider=NAME,
        kind=PromptKind.MODEL_DOWNGRADE_OFFER,
        scope="model",
        all_of=(_pattern(r"Continue now at lower priority"),),
        note="Changes service quality. Never automated.",
        verified_against=VERIFIED_AGAINST,
    ),
    PromptPattern(
        id="claude/model-downgrade",
        provider=NAME,
        kind=PromptKind.MODEL_DOWNGRADE_OFFER,
        scope="model",
        all_of=(
            _pattern(
                r"Switch to another model|No, keep my current model"
                r"|You're resuming .{0,80}session\. Continue with"
            ),
        ),
        note="Refuse model changes, including resume upgrades; never guess a decline key.",
        verified_against=VERIFIED_AGAINST,
    ),
)


class ClaudeAdapter(ProviderAdapter):
    """Recognises Claude Code's usage-limit prompts."""

    name = NAME
    patterns_version = PATTERNS_VERSION
    verified_versions = VERIFIED_VERSIONS
    reset_hint_ids = _WINDOW_LIMIT_IDS

    @property
    def patterns(self) -> tuple[PromptPattern, ...]:
        return PATTERNS

    def undated_reset_horizon(self, matched_ids: Iterable[str]) -> timedelta | None:
        """A five-hour banner never resets more than five hours after it is printed.

        Only the exact limit composer whose sole window limit is the five-hour
        one qualifies, the one screen that can get a timed trial:
        a bare clock more than five hours ahead, today or rolled to tomorrow,
        names a reset that has passed.
        A weekly, model, unknown or uncharted limit keeps the roll-forward.
        """
        ids = set(matched_ids)
        if "claude/limit-composer" not in ids:
            return None
        others = (_WINDOW_LIMIT_IDS - {"claude/limit-session"}) | {
            "claude/limit-unknown",
            "claude/limit-banner",
        }
        if "claude/limit-session" in ids and not ids & others:
            return SESSION_WINDOW
        return None

    def recognise(
        self,
        lines: list[str],
        *,
        now: datetime,
        live_lines: int = DEFAULT_LIVE_LINES,
    ) -> Recognition:
        """Recognise only the newest Claude turn or blocking prompt region.

        Konsole's visible screen can retain a complete paid-offer block above a
        later working turn. Claude's assistant marker or a submitted composer
        line starts a new region. An empty composer and the exact menu cursor
        do not: both belong to the blocking prompt immediately above them.
        Earlier limit scopes in one region remain useful, but command links
        before its newest limit headline are historical and cannot veto.
        """
        # An exact trailing panel may hide an already-armed wait. Never let
        # stripping it expose an actionable historical menu or ready prompt.
        # Keep the original screen for composer and permission validation.
        end = len(lines)
        while end and not lines[end - 1].strip():
            end -= 1
        panel_start = _without_agent_panel(lines, end)
        result = self._recognise_turn(lines, now=now, live_lines=live_lines)
        if panel_start != end:
            candidate = self._recognise_turn(lines[:panel_start], now=now, live_lines=live_lines)
            if candidate.action is None and any(
                match.pattern.kind is PromptKind.SELF_HEALING for match in candidate.matches
            ):
                result = candidate
        block, layout = _approval_frame(lines)
        danger = approval_danger(lines, block) if block is not None else ""
        composer_empty = _composer_empty(lines)
        headline = _limit_composer_headline(lines, result, composer_empty=composer_empty)
        if headline is not None and block is None:
            # The exact limit composer: the only input is the provider's own
            # suggestion, "continue", typed as a fresh message after the reset.
            matches = (*result.matches, PromptMatch(LIMIT_COMPOSER, line=lines[headline]))
            result = replace(
                result,
                matches=matches,
                retry_prompt=True,
                reset_at=self._derive_reset(
                    matches,
                    now=now,
                    horizon=self.undated_reset_horizon(match.id for match in matches),
                ),
            )
        return replace(
            result,
            composer_empty=composer_empty,
            active_evidence=_working(lines, result),
            # Enter would submit a draft. One on the cursor row already starts a
            # new turn; one on the rows below it leaves the affordance live.
            input_ready=not (
                result.state is SessionState.READY_TO_RESUME and _draft_below_cursor(lines)
            ),
            background_agents=panel_start != end
            or any(_STOP_AGENTS_HINT.search(line) for line in lines[max(0, end - 8) : end]),
            approval_prompt=block is not None and not danger,
            approval_fingerprint=fingerprint(block) if block is not None and not danger else "",
            approval_layout="" if block is not None else layout,
            approval_danger=danger,
            approval_shape=(
                approval_shape(lines)
                if block is None and result.state is SessionState.APPROVAL_PENDING
                else ""
            ),
            approval_footer=(
                approval_footer(lines)
                if layout == "footer" and result.state is SessionState.APPROVAL_PENDING
                else ""
            ),
        )

    def _recognise_turn(self, lines: list[str], *, now: datetime, live_lines: int) -> Recognition:
        """Original latest-turn scoping, without a panel-removal exception."""
        latest_turn = 0
        menu_cursor = re.compile(
            r"^\s*\N{HEAVY RIGHT-POINTING ANGLE QUOTATION MARK ORNAMENT}"
            r"\s*1\.\s*Stop and wait for limit to reset",
            re.IGNORECASE,
        )
        submitted = re.compile(r"^\s*\N{HEAVY RIGHT-POINTING ANGLE QUOTATION MARK ORNAMENT}\s+\S")
        # Any numbered item of a permission menu may carry the cursor, and
        # the menu belongs to the question just above it, not to a new turn.
        approval_cursor = re.compile(
            r"^\s*\N{HEAVY RIGHT-POINTING ANGLE QUOTATION MARK ORNAMENT}\s*[1-9]\.\s"
        )
        question = -APPROVAL_MENU_ROWS - 1
        for index, line in enumerate(lines):
            stripped = line.lstrip()
            if _APPROVAL_QUESTION.match(normalise_typography(line)):
                question = index
            in_menu = (
                bool(approval_cursor.search(line)) and 0 < index - question <= APPROVAL_MENU_ROWS
            )
            if stripped.startswith("●") or (
                submitted.search(line) and not menu_cursor.search(line) and not in_menu
            ):
                latest_turn = index
        live = lines[latest_turn:]
        latest_limit = 0
        for index, line in enumerate(live):
            if _LIMIT_HEADLINE.search(normalise_typography(line)):
                latest_limit = index
        scoped = [
            re.sub(r"/(?:upgrade|usage-credits|extra-usage)\b", "/historical-command", line)
            if index < latest_limit
            else line
            for index, line in enumerate(live)
        ]
        result = super().recognise(scoped, now=now, live_lines=live_lines)
        untested = _only_untested_headline(live)
        if untested:
            # A blocked scope vouches for the reset affordance's Enter, so a
            # wording that was never read from Claude must not fill it.
            result = replace(
                result,
                blocked_scopes=frozenset(
                    match.pattern.scope
                    for match in result.matches
                    if match.pattern.kind is PromptKind.LIMIT_BLOCKED
                    and match.id not in _WINDOW_LIMIT_IDS
                ),
            )
        if _wait_menu_at_bottom(lines) and not untested:
            return result
        # The screen stays blocked; only the keypress is withheld.
        return replace(
            result,
            matches=tuple(
                replace(match, pattern=replace(match.pattern, action=None))
                if match.id == _WAIT_MENU_ID
                else match
                for match in result.matches
            ),
        )


_WAIT_MENU_ID: Final = "claude/arm-automatic-wait"
#: The wait menu's rows from its footer upwards, each a whole screen row.
_WAIT_MENU_FOOTER = _pattern(r"^\s*Enter to confirm\s*\N{MIDDLE DOT}\s*Esc to cancel\s*$")
_WAIT_MENU_ITEMS: Final = (
    _pattern(r"^\s*3\.\s*Upgrade your plan\s*$"),
    _pattern(
        r"^\s*2\.\s*Wait here, then continue automatically (?:shortly|at " + _WAIT_TIME + r")\s*$"
    ),
    _pattern(
        r"^\s*\N{HEAVY RIGHT-POINTING ANGLE QUOTATION MARK ORNAMENT}"
        r"\s*1\.\s*Stop and wait for limit to reset\s*$"
    ),
)


def _wait_menu_at_bottom(lines: list[str]) -> bool:
    """Whether the exact wait menu is the last thing on the screen.

    An agent quoting the menu always has at least its composer below the quote.
    Down-then-Enter would then land there, so words alone never earn it.
    """
    rows = [normalise_typography(line) for line in lines]
    while rows and not rows[-1].strip():
        rows.pop()
    if not rows or not _WAIT_MENU_FOOTER.match(rows.pop()):
        return False
    while rows and not rows[-1].strip():
        rows.pop()
    items = rows[: -len(_WAIT_MENU_ITEMS) - 1 : -1]
    return len(items) == len(_WAIT_MENU_ITEMS) and all(
        item.match(row) for item, row in zip(_WAIT_MENU_ITEMS, items, strict=True)
    )


_LIMIT_HEADLINE = _pattern(_LIMIT_HEADLINE_TEXT)
_TESTED_HEADLINE = _pattern(_TESTED_HEADLINE_TEXT)


def _only_untested_headline(live: list[str]) -> bool:
    """A limit is stated, but in no wording that was read from Claude itself."""
    text = " ".join(normalise_typography(line).strip() for line in live)
    return bool(_LIMIT_HEADLINE.search(text)) and not _TESTED_HEADLINE.search(text)


_CREDITS_OFFER_ID: Final = "claude/usage-credits-offer"
_HEADLINE_ROW_START = r"^\s*(?:[\u23bf\u2514]\s*)?"
_HEADLINE_ROW_RESET = r"\s*\N{MIDDLE DOT}\s*resets?\s+\S.*$"
_LIMIT_HEADLINE_ROW = _pattern(_HEADLINE_ROW_START + _LIMIT_HEADLINE_TEXT + _HEADLINE_ROW_RESET)
_TESTED_HEADLINE_ROW = _pattern(_HEADLINE_ROW_START + _TESTED_HEADLINE_TEXT + _HEADLINE_ROW_RESET)
#: The passive paid hint Claude prints under a window limit. Typing a message
#: into the composer cannot run either slash command.
_LIMIT_HINT_ROW = re.compile(
    r"^\s*(?:/upgrade or )?/(?:usage-credits|extra-usage) to finish what you're working on\.\s*$"
)
#: The turn summary Claude leaves above an idle composer ("✳ Crunched for 0s ·
#: done 7:31 PM"). Spinner glyph, one verb, a duration and an optional time.
_TURN_SUMMARY_ROW = re.compile(
    r"^\s*\S\s+\S+ for (?:\d+[hms]\s*)+(?:\N{MIDDLE DOT}\s*done \d{1,2}:\d{2}\s*[AP]M)?\s*$"
)
#: Claude Code 2.1.341 right-aligns a cold-cache hint under an idle turn once
#: its prompt cache expired, as during a long limit wait ("~113k uncached ·
#: /clear to start fresh"). Passive: nothing is run by typing a message.
_CACHE_HINT_ROW = re.compile(
    r"^\s*~\d+(?:\.\d+)?k uncached(?:\s*\N{MIDDLE DOT}\s*/clear to start fresh)?\s*$"
)
#: The footer hint Claude shows while background agents run.
_STOP_AGENTS_HINT = re.compile(r"\bto stop background agents\b", re.IGNORECASE)
#: Claude's own working indicator, and its assistant marker.
_WORKING_ROW = re.compile(r"\besc to interrupt\b", re.IGNORECASE)
_ASSISTANT_ROW = re.compile(r"^\s*\N{BLACK CIRCLE}\s+\S")

#: Proposed only for the exact limit composer below; never matched as text.
LIMIT_COMPOSER: Final = PromptPattern(
    id="claude/limit-composer",
    provider=NAME,
    kind=PromptKind.LIMIT_BLOCKED,
    scope="session",
    all_of=(),
    action=ResumeAction(
        kind=ActionKind.TEXT_THEN_ENTER,
        text="continue",
        requires_policy="allow_claude_timed_resume",
    ),
    note="Exact window-limit banner above an empty composer; typed after the printed reset.",
    verified_against=VERIFIED_AGAINST,
)


def _limit_composer_headline(
    lines: list[str], result: Recognition, *, composer_empty: bool
) -> int | None:
    """The row of an exact window-limit banner directly above an empty composer.

    Between that banner and the composer only blank rows, Claude's rules, its
    passive paid hint and the finished-turn summary may appear. A menu, a
    question, a draft, a self-healing wait, a credit/spend/admin cap, a
    downgrade offer or any other row leaves the screen manual.
    """
    ids = set(result.matched_ids)
    if not (
        composer_empty
        and result.state is SessionState.LIMIT_BLOCKED
        and result.reset_at is not None
        and ids & _WINDOW_LIMIT_IDS
        and ids <= _WINDOW_LIMIT_IDS | {_CREDITS_OFFER_ID}
        and set(result.vetoes) <= {f"paid-action-required:{_CREDITS_OFFER_ID}"}
    ):
        return None
    end = len(lines)
    while end and not lines[end - 1].strip():
        end -= 1
    end = _without_agent_panel(lines, end)
    composer = next(
        (
            index
            for index in range(end - 1, max(0, end - CLAUDE_COMPOSER_ROWS) - 1, -1)
            if lines[index].strip().startswith(_COMPOSER_GLYPH)
        ),
        -1,
    )
    for index in range(composer - 1, -1, -1):
        row = normalise_typography(lines[index])
        if _TESTED_HEADLINE_ROW.match(row):
            return index
        if not (
            not row.strip()
            or _RULE_ROW.match(row)
            or _LIMIT_HINT_ROW.match(row)
            or _TURN_SUMMARY_ROW.match(row)
            or _CACHE_HINT_ROW.match(row)
        ):
            return None
    return None


def _working(lines: list[str], result: Recognition) -> bool:
    """Claude visibly working below any limit banner: spinner or assistant output.

    The background-agent panel marks its selected row with the assistant glyph.
    It is chrome that says nothing about the main thread, so it is cut first.
    """
    if result.state is not SessionState.ACTIVE or result.matches:
        return False
    last_limit = max(
        (
            index
            for index, line in enumerate(lines)
            if _LIMIT_HEADLINE_ROW.match(normalise_typography(line))
        ),
        default=-1,
    )
    end = len(lines)
    while end and not lines[end - 1].strip():
        end -= 1
    end = _without_agent_panel(lines, end)
    return any(
        _WORKING_ROW.search(line) or _ASSISTANT_ROW.match(line)
        for line in lines[last_limit + 1 : end]
    )


#: Claude draws its composer cursor with this glyph; the menu cursor uses it too.
_COMPOSER_GLYPH = "\N{HEAVY RIGHT-POINTING ANGLE QUOTATION MARK ORNAMENT}"
#: The composer sits at the bottom, under at most a rule and a status line or
#: two. A cursor glyph further up is a submitted turn, not the input box.
CLAUDE_COMPOSER_ROWS: Final = 6
#: The horizontal rule Claude draws above and below its input box.
_RULE_ROW = re.compile(r"^\s*[\u2500\u2501\u2581\u2594]{8,}\s*$")
#: Claude Code 2.1.292 lists running subagents under its status lines: the
#: main thread row first, then one row per agent, the selected one filled.
_AGENT_PANEL_MAIN = re.compile(r"^\s*[\u25cf\u25ef]\s+main\s*$")
_AGENT_PANEL_ROW = re.compile(r"^\s*[\u25cf\u25ef]\s+\S")


def _without_agent_panel(lines: list[str], end: int) -> int:
    """The end of ``lines[:end]`` once a trailing background-agent panel is cut.

    Only the exact tested shape is cut: a blank row, the ``main`` row, then
    agent rows down to the bottom. Anything else leaves ``end`` unchanged, so
    an unknown panel row keeps the composer out of reach and fails closed.
    """
    index = end
    while (
        index
        and _AGENT_PANEL_ROW.match(lines[index - 1])
        and not _AGENT_PANEL_MAIN.match(lines[index - 1])
    ):
        index -= 1
    if index < 2 or not _AGENT_PANEL_MAIN.match(lines[index - 1]) or lines[index - 2].strip():
        return end
    index -= 2
    while index and not lines[index - 1].strip():
        index -= 1
    return index


def _composer_empty(lines: list[str]) -> bool:
    """True only when the newest cursor row near the bottom is an empty composer.

    A draft, a placeholder suggestion and a menu cursor all carry text after
    the glyph and are therefore not empty; so is a screen without the glyph.
    The row right below the cursor must be the input box's closing rule: a
    multi-line draft begun with Shift+Enter leaves the cursor row empty and puts
    its text on continuation rows, which only that rule tells apart from the
    status line. A background-agent panel below the status lines is chrome
    and is cut first.
    """
    end = len(lines)
    while end and not lines[end - 1].strip():
        end -= 1
    end = _without_agent_panel(lines, end)
    for index in range(end - 1, max(0, end - CLAUDE_COMPOSER_ROWS) - 1, -1):
        stripped = lines[index].strip()
        if stripped.startswith(_COMPOSER_GLYPH):
            if stripped[len(_COMPOSER_GLYPH) :].strip():
                return False
            return index + 1 < end and bool(_RULE_ROW.match(lines[index + 1]))
    return False


def _draft_below_cursor(lines: list[str]) -> bool:
    """Whether the newest framed, empty cursor row has draft text below it.

    The input box is the lowest cursor row directly under a solid rule. Only
    its closing rule may follow an empty cursor row; any other row there is a
    draft begun with Shift+Enter. The whole screen is searched because a long
    draft pushes the cursor row far up. A cursor row without a rule above it is
    an unframed composer, which shows no draft this way.
    """
    below = next(
        (
            lines[index + 1 : index + 2]
            for index in range(len(lines) - 1, 0, -1)
            if lines[index].strip() == _COMPOSER_GLYPH and _RULE_ROW.match(lines[index - 1])
        ),
        None,
    )
    return below is not None and not any(_RULE_ROW.match(line) for line in below)


#: How many rows below the question a menu item may sit: four items, wrapped
#: rows for the two middle choices, and room for a blank row.
APPROVAL_MENU_ROWS: Final = 10
#: How far above the menu the permission box's top rule may sit. The box holds
#: a tool header, the command or diff, and a sentence or two; a rule further up
#: belongs to something else, and then the shape is not the tested one.
APPROVAL_BOX_ROWS: Final = 40
#: While background agents run, Claude appends its stop-agents hint to the
#: footer. Before the first chord it says "twice"; after that chord it says
#: "again". The key chord is the user's binding and both exact states were
#: observed live.
_KEY_CHORD = r"(?:[a-z]+\+)+[a-z0-9]+"
#: The hint for reporting an unwanted permission prompt, "ctrl+x r to report
#: unwanted prompt" (the chord again the user's binding). Once pressed it
#: becomes a "reported" notice, which is not accepted: the operator has
#: already acted on the box.
_FOOTER_STOP_AGENTS = (
    _KEY_CHORD + r"(?: " + _KEY_CHORD + r"){0,2} (?:twice|again) to stop background agents"
)
#: The footer is a row of hint pieces joined by middle dots. Claude moves and
#: reorders them between releases (2.1.336 closes with the report hint,
#: 2.1.339 ends in "Esc to cancel" and moves the report hint into the header
#: row whenever it shows one), so their order carries no meaning: Enter on
#: the menu does the same whatever the hints say. Each piece must be one of
#: these observed hints, word for word, at most once, and "Esc to cancel" must
#: be among them; a reworded, repeated, unknown or "reported" piece fails
#: closed.
_FOOTER_REPORT = _KEY_CHORD + r"(?: (?:" + _KEY_CHORD + r"|[a-z0-9]))? to report unwanted prompt"
_FOOTER_PIECES: Final = (
    ("esc", re.compile(r"Esc to cancel", re.IGNORECASE)),
    ("tab", re.compile(r"Tab to amend", re.IGNORECASE)),
    ("stop-agents", re.compile(_FOOTER_STOP_AGENTS, re.IGNORECASE)),
    ("report", re.compile(_FOOTER_REPORT, re.IGNORECASE)),
)
_FOOTER_SPLIT = re.compile(r"\s*\N{MIDDLE DOT}\s*")


def _is_approval_footer(text: str) -> bool:
    """Whether a row is Claude's permission footer: known hints, any order."""
    kinds = []
    for piece in _FOOTER_SPLIT.split(text.strip()):
        kind = next((name for name, hint in _FOOTER_PIECES if hint.fullmatch(piece)), None)
        if kind is None or kind in kinds:
            return False
        kinds.append(kind)
    return "esc" in kinds


#: A permission box taller than the window gets Claude's warning-coloured
#: scroll hint, " \u2191 N more line(s) ", in its lowest free row (the blank row
#: above the footer) or, with no free row, one row below the footer. Only the
#: bare hint is accepted; a note, another arrow or a missing count is not.
_SCROLL_HINT = re.compile(r"^ \u2191 [1-9]\d{0,4} more lines?\s*$")
_APPROVAL_YES = re.compile(rf"^\s*{_COMPOSER_GLYPH}\s*1\.\s*Yes\s*$")
_APPROVAL_YES_AND = re.compile(r"^\s*(?P<number>[23])\.\s*Yes, and\s+\S")
_APPROVAL_NO = re.compile(r"^\s*(?P<number>[2-4])\.\s*No(?:\s*$|,\s)")
_APPROVAL_ITEM = re.compile(r"^\s*\d+\.\s")
#: "Do you want to proceed?", "... overwrite settings.local.json?",
#: "... create notes.md?", "... make this edit to cli.py?": one whole row.
_APPROVAL_QUESTION = re.compile(r"^\s*Do you want to \S.{0,200}\?\s*$")
#: The dashed rule Claude draws between a file preview and the question.
_DASHED_ROW = re.compile(r"^\s*[\u254c\u2504\u2508]{8,}\s*$")
#: Explanation families Claude composes between a full-window command preview
#: and its permission question. Each sentence comes from one of Claude Code's
#: current fixed templates (read from its binary and live screens); only the
#: inserted path, command, rule or classifier name varies. Joining the bounded
#: rows removes soft wrapping without accepting unrelated assistant prose in
#: the fallback frame: every sentence must match a template.
_EXPLANATION_SENTENCE = (
    r"(?:"
    # "<what> cannot be checked against the read block (...)": computed paths,
    # subshells, stdin code, unsafe environment prefixes, unlisted sed scripts.
    r"\S.{0,240}?cannot be checked against the read block"
    r"(?: \(permissions\.blockReadsOutsideWorkingDirectories\))?"
    r"(?: or the Read deny rules\. Spell the path without the glob\.)?"
    # Claude appends one fixed clause to every read-block ask it
    # raises for a command its shell parser cannot analyze (stdin code,
    # heredocs, subshells, parser refusals); the reason before it loses its
    # final period.
    r"|\S.{0,240}?; under the read block \(permissions\.blockReadsOutsideWorkingDirectories\)"
    r" a command the shell parser cannot analyze asks the person"
    # The fixed reason for a command no allow rule matches.
    r"|This command requires approval"
    # The read-block refusal with its fixed advice (Claude Code 2.1.337). Its
    # write-block and file-tool siblings were not observed and stay unknown.
    r"|Reads outside the working directories are blocked"
    r" \(permissions\.blockReadsOutsideWorkingDirectories\)\."
    r" Add the directory with /add-dir, or remove that setting\."
    # Shell constructs the safety parser refuses to reason about.
    r"|Contains (?:[a-z]+(?:_[a-z]+)+|brace with quote character \(expansion obfuscation\)"
    r"|zsh (?:~\[ dynamic directory syntax|=cmd equals expansion|<N-M> numeric-range glob)"
    r"|backslash-escaped whitespace|Unicode whitespace|control characters|lone surrogate)"
    # Auto-mode rules and classifiers that ask instead of deciding.
    r"|(?:Ask r|R)ule \S.{0,200}? overrides auto mode(?: for this command)?\."
    r"|/permissions to let auto mode decide"
    r"|(?:Auto mode classifier|Classifier \S.{0,80}?) requires confirmation for this command\."
    r")"
)
_APPROVAL_EXPLANATION = re.compile(
    rf"^{_EXPLANATION_SENTENCE}(?: {_EXPLANATION_SENTENCE}){{0,3}}$",
    re.IGNORECASE,
)
#: The permission box's left border, drawn before every explanation row of
#: Claude Code 2.1.329. It is framing, not explanation text.
_BOX_BORDER = re.compile(r"^\s*\u2502\s?")


def _approval_frame(lines: list[str]) -> tuple[list[str] | None, str]:
    """The exact tested permission box at the bottom of the screen, or None.

    Reading upwards from the last non-blank row it must find, each on rows of
    their own: the "Esc to cancel" footer, blank rows, the last item "No"
    (item 2, or item 3 with "No, and tell Claude ..."), for three items a
    "2. Yes, and ..." item whose text may wrap, the cursor on "1. Yes", and a
    "Do you want to ...?" question. Above the question sits the box's solid
    top rule, or - when a preview fills the window - a nearby dashed rule and
    the visible permission explanation above the question. The cursor anywhere
    else, a fifth item, a reworded item or text below the footer is another
    shape and yields None. The one exception is Claude's bare scroll hint for
    a box taller than the window: exactly once, either in place of the blank
    row above the footer or as the last row below it. It stays in the
    fingerprint, so a changed count is a changed box.
    Enter on this shape selects item 1, the one-time "Yes"; a "Yes, and ..."
    item is never reached.
    """
    end = len(lines)
    while end and not lines[end - 1].strip():
        end -= 1
    footer = end - 1
    scrolled = end >= 2 and bool(_SCROLL_HINT.match(lines[footer]))
    if scrolled:
        footer -= 1
    if footer < 3 or not _is_approval_footer(normalise_typography(lines[footer])):
        return None, "footer"
    row = footer - 1
    if not scrolled and row >= 0 and _SCROLL_HINT.match(lines[row]):
        scrolled = True
        row -= 1
    while row >= 0 and not lines[row].strip():
        row -= 1
    last = _APPROVAL_NO.match(lines[row]) if row >= 0 else None
    if last is None:
        return None, "last-item"
    row -= 1
    for expected in range(int(last.group("number")) - 1, 1, -1):
        # Each middle item is "Yes, and ...". Its text may wrap, but no blank,
        # cursor or other numbered item may be hidden inside the wrapped rows.
        while row >= 0:
            middle = _APPROVAL_YES_AND.match(lines[row])
            if middle is not None:
                if int(middle.group("number")) != expected or _COMPOSER_GLYPH in lines[row]:
                    return None, "middle-item"
                row -= 1
                break
            if _APPROVAL_ITEM.match(lines[row]) or _COMPOSER_GLYPH in lines[row]:
                return None, "middle-item"
            if not lines[row].strip() or footer + 1 - row > APPROVAL_MENU_ROWS + 2:
                return None, "middle-item"
            row -= 1
        else:
            return None, "middle-item"
    if row < 1 or not _APPROVAL_YES.match(lines[row]):
        return None, "yes-cursor"
    question = row - 1
    if not _APPROVAL_QUESTION.match(normalise_typography(lines[question])):
        return None, "question"
    # The scroll hint proves the box's own top rule is off screen, so a solid
    # rule above the question would be preview text, never the box top.
    box_top = None if scrolled else _top_rule(lines, question)
    if box_top is not None and question - box_top <= APPROVAL_BOX_ROWS:
        return lines[box_top:end], "exact"
    # A full-height command preview can scroll the solid rule away. Current
    # Claude leaves its dashed separator followed by up to four permission
    # explanation rows before the question. Bind every visible row from that
    # separator into the fingerprint; a numbered item or cursor in this region
    # is not an explanation and keeps the shape unknown.
    for top in range(question - 1, max(-1, question - 6), -1):
        if _DASHED_ROW.match(lines[top]):
            between = lines[top + 1 : question]
            if any(_APPROVAL_ITEM.match(line) or _COMPOSER_GLYPH in line for line in between):
                return None, "explanation"
            explanation = " ".join(
                _BOX_BORDER.sub("", line).strip() for line in between if line.strip()
            )
            if explanation and not _APPROVAL_EXPLANATION.fullmatch(
                normalise_typography(explanation)
            ):
                return None, "explanation"
            # This separator closes the command or file preview. Bind the
            # visible preview itself as well as the reason and menu so a
            # changed command cannot inherit an approval from the prior scan.
            # That is every row from the box's top rule, however far up it is,
            # or every captured row when the rule is out of view.
            return lines[box_top or 0 : end], "exact"
    return None, "box-top"


def _top_rule(lines: list[str], question: int) -> int | None:
    """The nearest solid rule above the question that is the box's top, if visible.

    A file box draws a dashed rule on either side of its preview, so a solid
    row with fewer than two of them below it is a row of the previewed file.
    """
    dashes = 2 if _FILE_QUESTION.match(normalise_typography(lines[question])) else 0
    for row in range(question - 1, -1, -1):
        if _DASHED_ROW.match(lines[row]):
            dashes -= 1
        elif dashes <= 0 and _RULE_ROW.match(lines[row]):
            return row
    return None


#: A file-edit box whose header, and with it the folder it writes to, is hidden.
PATH_CUT_OFF: Final = "path-cut-off"
#: Names that stay answerable without their folder: source and documents. A
#: settings, shell or service file, a dotfile or a bare name such as "config"
#: can be an agent's own settings, a credential or a system file somewhere.
_ORDINARY_FILE = re.compile(
    r"[\s/](?!\.)[^\s/]+\.(?:md|rst|txt|csv|svg|html?|css|scss|py|pyi|js|jsx|ts|tsx|vue|qml"
    r"|c|cc|cpp|h|hh|hpp|rs|go|java|kt|swift|sql|tex)\?\s*$",
    re.IGNORECASE,
)
#: A file-edit box: its preview is the file's content, not a command.
_FILE_QUESTION = re.compile(
    r"^\s*Do you want to (?:make this edit to|create|overwrite) \S", re.IGNORECASE
)


def approval_danger(lines: list[str], block: list[str]) -> str:
    """The danger rule an exact permission box matches, or empty.

    A file-edit box is judged by where it writes: its header rows above the
    preview and its question, never the file content, which is code that may
    mention anything. Every other box - a shell command, a directory, an
    unknown kind - is judged on all its rows from the box's top rule, wherever
    that rule is on the screen. Without a visible top rule, or with Claude's
    "more lines" hint, part of the box is out of view: a command may continue
    there (``command-cut-off``), however harmless the visible part is. A file box
    then shows only the file's name, not its folder: unless the name is that of
    an ordinary source or document file it is ``path-cut-off``.
    """
    end = len(lines)
    while end and not lines[end - 1].strip():
        end -= 1
    # Folded as in the frame check, which accepted this very row.
    question, asked = next(
        (row, text)
        for row in range(end - 1, -1, -1)
        if _APPROVAL_QUESTION.match(text := normalise_typography(lines[row]))
    )
    top = _top_rule(lines, question)
    if top is None or any(_SCROLL_HINT.match(line) for line in block):
        if _FILE_QUESTION.match(asked):
            return path_danger([asked]) or ("" if _ORDINARY_FILE.search(asked) else PATH_CUT_OFF)
        return command_danger(block, cut_off=True)
    if _FILE_QUESTION.match(asked):
        preview = next(
            (row for row in range(top + 1, question) if _DASHED_ROW.match(lines[row])), question
        )
        return path_danger([*lines[top:preview], asked])
    return command_danger(lines[top:end])


def _approval_block(lines: list[str]) -> list[str] | None:
    """The exact tested permission box at the bottom of the screen, or None."""
    return _approval_frame(lines)[0]


def approval_layout(lines: list[str]) -> str:
    """Name the first permission-frame check a screen fails, or ``exact``.

    A stage name - ``footer``, ``last-item``, ``middle-item``, ``yes-cursor``,
    ``question``, ``box-top`` or ``explanation`` - carries no screen text, so
    it may be logged to show which part of an unsupported layout to capture.
    """
    return _approval_frame(lines)[1]


#: The words of Claude's own footer hints. A footer row the frame refuses is
#: logged as these words only: every other token becomes "?", so a refusal
#: names the unknown hint (a reworded "repeat to stop background agents", a
#: new "ctrl+e to explain") without ever logging screen text.
_FOOTER_WORDS: Final = frozenset(
    {
        *("again", "agents", "alt", "amend", "and", "background", "cancel", "collapse"),
        *("confirm", "ctrl", "details", "diff", "edit", "enter", "esc", "expand"),
        *("explain", "for", "hide", "in", "interrupt", "more", "navigate", "now"),
        *("options", "or", "press", "preview", "prompt", "repeat", "report", "reported"),
        *("run", "scroll", "select", "shift", "show", "stop", "tab", "thanks"),
        *("the", "this", "to", "toggle", "twice", "unwanted", "view", "wait"),
    }
)
_FOOTER_KEY = re.compile(rf"^{_KEY_CHORD}$", re.IGNORECASE)


def approval_footer(lines: list[str]) -> str:
    """A refused footer row's hints, piece by piece, without its text.

    Each middle-dot piece becomes its known hint name (``esc``, ``tab``,
    ``stop-agents``, ``report``) or, when unknown, its words joined by
    ``+``: a word of Claude's hint vocabulary stays, a key chord is ``KEY``,
    a number ``N`` and anything else ``?``. Pieces are joined by commas,
    so ``esc,tab,KEY+KEY+repeat+to+stop+background+agents`` names a reworded
    stop-agents hint. The row read is the one the frame calls the footer: the
    last non-blank row, or the one above Claude's bare scroll hint.
    """
    end = len(lines)
    while end and not lines[end - 1].strip():
        end -= 1
    if not end:
        return ""
    footer = end - 1
    if end >= 2 and _SCROLL_HINT.match(lines[footer]):
        footer -= 1
    pieces = []
    for piece in _FOOTER_SPLIT.split(normalise_typography(lines[footer]).strip()):
        kind = next((name for name, hint in _FOOTER_PIECES if hint.fullmatch(piece)), None)
        if kind is not None:
            pieces.append(kind)
            continue
        words = []
        for word in piece.split():
            lowered = word.lower()
            if lowered in _FOOTER_WORDS:
                words.append(lowered)
            elif _FOOTER_KEY.match(word):
                words.append("KEY")
            elif word.isdigit():
                words.append("N")
            else:
                words.append("?")
        pieces.append("+".join(words) or "-")
    return ",".join(pieces)


#: How many rows above the bottom a refused box's shape describes: a tall
#: preview, its separators, the explanation, menu and footer.
APPROVAL_SHAPE_ROWS: Final = 60


def _row_kind(line: str) -> str:
    """One letter for what a row is, never what it says."""
    text = normalise_typography(line)
    if not line.strip():
        return "_"
    checks = (
        ("F", _is_approval_footer(text)),
        ("H", _SCROLL_HINT.match(line)),
        ("Y", _APPROVAL_YES.match(line)),
        ("A", _APPROVAL_YES_AND.match(line)),
        ("N", _APPROVAL_NO.match(line)),
        ("I", _APPROVAL_ITEM.match(line)),
        ("Q", _APPROVAL_QUESTION.match(text)),
        ("R", _RULE_ROW.match(line)),
        ("D", _DASHED_ROW.match(line)),
        ("B", _BOX_BORDER.match(line)),
    )
    return next((kind for kind, matched in checks if matched), "T")


def approval_shape(lines: list[str]) -> str:
    """A refused permission box's row structure, top to bottom, without text.

    Each row of the bottom ``APPROVAL_SHAPE_ROWS`` becomes one letter - ``F``
    footer, ``H`` scroll hint, ``Y`` cursor on "1. Yes", ``A`` "Yes, and",
    ``N`` "No", ``I`` other item, ``Q`` question, ``R`` solid rule, ``D``
    dashed rule, ``B`` bordered row, ``T`` other text, ``_`` blank - and runs
    are counted (``B51D1Q1``). Unlike screen text it may be logged, so a box
    that vanishes within a second still says which rows it had.
    """
    end = len(lines)
    while end and not lines[end - 1].strip():
        end -= 1
    kinds = [_row_kind(line) for line in lines[max(0, end - APPROVAL_SHAPE_ROWS) : end]]
    return "".join(f"{kind}{len(list(run))}" for kind, run in groupby(kinds))
