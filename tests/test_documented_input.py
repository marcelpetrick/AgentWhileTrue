# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The documents name what is typed by default, whom it reaches and what refuses it."""

from pathlib import Path

import pytest

from agent_while_true.config import Policy

ROOT = Path(__file__).resolve().parent.parent


def _text(name: str) -> str:
    return " ".join((ROOT / name).read_text(encoding="utf-8").split())


README = "README.md"
USAGE = "docs/USAGE.md"
ARCHITECTURE = "docs/ARCHITECTURE.md"
AGENTS = "AGENTS.md"

STATED = [
    # What full-auto types without being asked.
    (README, "on by default (`ALLOW_CLAUDE_AUTO_WAIT`, `ALLOW_CLAUDE_TIMED_RESUME`)"),
    (README, "continuing Codex after a usage limit is an explicit opt-in"),
    (README, "Claude's by default, Codex's only when opted in"),
    (USAGE, "A bare Enter is for Claude's reset affordance only"),
    (USAGE, "[Timed retries](#timed-retries)"),
    (README, "every eligible Claude and Codex tab, watched or not"),
    # Busy, skipped and refused tabs.
    (USAGE, "a screen that cannot be read, exhausted quota"),
    (USAGE, "A tab whose screen cannot be read is skipped as `screen-unreadable`"),
    (USAGE, "whatever `VISIBLE_LINES` is set to"),
    (AGENTS, "unreadable screen, exhausted quota"),
    (AGENTS, "or a screen that cannot be read"),
    (ARCHITECTURE, "`MENU_CURSOR`) reads the whole window, whatever `VISIBLE_LINES`"),
    (ARCHITECTURE, "unreadable screen"),
    # Retries.
    (ARCHITECTURE, "A verified Enter blocks an identical Claude reset prompt until another limit"),
    (ARCHITECTURE, "counts as working evidence even when the danger veto"),
    (USAGE, "Identical-looking Claude reset prompts of one process share this budget"),
    # Quota, classification and dates.
    (USAGE, "only confirms a process that itself looks like a Codex launcher"),
    (USAGE, "reported in different open rollouts of the same process"),
    (ARCHITECTURE, "newest valid report of each limit"),
    ("docs/PERFORMANCE.md", "walks the process tree twice"),
    (USAGE, "at Jan 2, 2027, 7pm"),
    (ARCHITECTURE, "rows of the limit banner"),
    (ARCHITECTURE, "outside the calendar"),
    # Boxes left to the operator.
    (USAGE, "an edit overlay without its `Destination:` row"),
    (ARCHITECTURE, "two dashed rules between it and the question"),
    (ARCHITECTURE, "an edit overlay without a destination is not exact"),
    # Operating and contributing.
    (USAGE, "the process id, the version and whether Codex auto-resume is enabled"),
    (USAGE, "CLAUDE_SETTINGS_FILE=~/.claude-dmo/settings.json scripts/install-claude-bridge.sh"),
    (USAGE, "CLAUDE_SETTINGS_FILE=~/.claude-dmo/settings.json agent-while-true doctor"),
    (USAGE, "systemctl --user reset-failed agent-while-true.service"),
    (AGENTS, "python3 scripts/history_chart.py"),
    (AGENTS, "`doctor` and every other host-facing command must be refused"),
]

WITHDRAWN = [
    (README, "separate, explicit opt-ins"),
    (README, "each eligible selected session"),
    (README, "or the narrowly opted-in Codex timed-trial gate"),
    (USAGE, "carries the mode, process id and version only"),
    (AGENTS, "once Docker support exists"),
    (AGENTS, "`doctor` must truthfully report"),
]


@pytest.mark.parametrize(("name", "statement"), STATED)
def test_document_states(name: str, statement: str) -> None:
    assert statement in _text(name)


@pytest.mark.parametrize(("name", "claim"), WITHDRAWN)
def test_document_no_longer_claims(name: str, claim: str) -> None:
    assert claim not in _text(name)


def test_the_stated_defaults_are_the_shipped_ones() -> None:
    policy = Policy()

    assert policy.allow_claude_auto_wait
    assert policy.allow_claude_timed_resume
    assert policy.allow_codex_capacity_retry
    assert not policy.allow_codex_auto_resume


def test_the_whips_delivery_report_stays_in_the_whip_section() -> None:
    usage = _text(USAGE)
    hibernate = usage.index("### The hibernate key")

    assert usage.index("The log records the phrase number") < hibernate
