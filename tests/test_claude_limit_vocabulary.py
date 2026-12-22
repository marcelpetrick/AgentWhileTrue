# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Every limit window reads as blocked in either wording; only tested ones act."""

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from agent_while_true import fsm, providers
from agent_while_true.providers.base import ActionKind, PromptKind
from agent_while_true.states import SessionState
from tests import harness, screens

NOW = datetime(2026, 12, 22, 12, 0, tzinfo=ZoneInfo("Europe/Berlin"))
WINDOWS = {
    "session": "limit-session",
    "5-hour": "limit-session",
    "weekly": "limit-weekly",
    "Opus": "limit-opus",
    "Sonnet": "limit-sonnet",
    "fast": "limit-fast",
    "Fable": "limit-fable",
    "usage": "limit-generic",
    "": "limit-generic",
}
UNTESTED = [window for window in WINDOWS if window != "Fable"]


def _claude(lines: list[str]):
    return providers.CLAUDE.recognise(lines, now=NOW)


def _headline(verb: str, window: str) -> str:
    name = f"{window} limit".strip()
    return f"  ⎿  You've {verb} your {name} · resets 2pm (Europe/Berlin)"


@pytest.mark.parametrize("verb", ["hit", "reached"])
@pytest.mark.parametrize("window", WINDOWS)
def test_every_window_blocks_in_either_wording(verb: str, window: str) -> None:
    result = _claude([_headline(verb, window)])

    assert result.state is SessionState.LIMIT_BLOCKED
    assert result.matched_ids == (f"claude/{WINDOWS[window]}",)
    assert result.reset_at == datetime(2026, 12, 22, 14, 0, tzinfo=NOW.tzinfo)


@pytest.mark.parametrize(
    "line",
    [
        "You've reached your usage credit limit",
        "You've reached your monthly spend limit",
        "You've reached your org's monthly spend limit",
        "You've reached your individual usage limit",
    ],
)
def test_a_cap_no_wait_ends_is_a_veto_in_either_wording(line: str) -> None:
    for text in (line, line.replace("reached", "hit")):
        result = _claude([f"  ⎿  {text}"])
        assert result.state is SessionState.LIMIT_BLOCKED
        assert any(veto.startswith("paid-action-required:") for veto in result.vetoes)


def _composer(headline: str) -> list[str]:
    banner = next(i for i, line in enumerate(screens.CLAUDE_LIMIT_COMPOSER) if "hit your" in line)
    screen = list(screens.CLAUDE_LIMIT_COMPOSER)
    screen[banner] = headline
    return screen


@pytest.mark.parametrize("window", UNTESTED)
def test_an_unobserved_wording_never_earns_a_timed_continuation(window: str) -> None:
    result = _claude(_composer(_headline("reached", window)))

    assert result.composer_empty
    assert result.state is SessionState.LIMIT_BLOCKED
    assert not result.retry_prompt
    assert result.action is None


def test_the_tested_wordings_keep_their_timed_continuation() -> None:
    for verb, window in [("reached", "Fable"), *(("hit", window) for window in WINDOWS)]:
        assert _claude(_composer(_headline(verb, window))).retry_prompt


@pytest.mark.parametrize("window", UNTESTED)
def test_an_unobserved_wording_never_arms_the_wait_menu(window: str) -> None:
    menu = screens.CLAUDE_LIMIT_MENU_WITHOUT_BANNER
    result = _claude([_headline("reached", window), "", *menu])

    assert result.state is SessionState.LIMIT_BLOCKED
    assert result.action is None


def test_a_tested_banner_beside_an_unobserved_one_still_arms_the_wait() -> None:
    menu = screens.CLAUDE_LIMIT_MENU_WITHOUT_BANNER
    result = _claude([_headline("reached", "weekly"), _headline("hit", "session"), "", *menu])

    assert result.action is not None
    assert result.action.kind is ActionKind.ARROW_DOWN_THEN_ENTER


def test_the_supervisor_anchors_exactly_the_reset_bearing_banners() -> None:
    adapters = providers.all_adapters()
    known = {pattern.id: pattern for adapter in adapters for pattern in adapter.patterns}

    assert providers.CLAUDE.reset_hint_ids == {f"claude/{name}" for name in WINDOWS.values()}
    assert providers.CODEX.reset_hint_ids == {"codex/try-again-at"}
    assert frozenset().union(*(a.reset_hint_ids for a in adapters)) == fsm._RESET_HINT_IDS
    for hint in fsm._RESET_HINT_IDS:
        assert known[hint].kind in {PromptKind.LIMIT_BLOCKED, PromptKind.WILL_NOT_SELF_RESUME}


@pytest.mark.parametrize(("verb", "sent"), [("hit", 1), ("reached", 0)])
def test_an_unobserved_wording_never_vouches_for_the_reset_affordance(
    tmp_path: Path, verb: str, sent: int
) -> None:
    """A fresh watcher presses Enter only below a banner wording read from Claude."""
    screen = [
        line.replace("hit your", f"{verb} your") for line in screens.CLAUDE_2_1_341_RESET_ENTER
    ]
    kit = harness.build(tmp_path)
    info = kit.inspector.add_claude(4101)
    ref = kit.terminal.add("/Sessions/1", shell_pid=100, foreground_pid=info.pid, screen=screen)
    kit.supervisor.select(ref, info.identity, "claude", "reset affordance")

    decision = kit.supervisor.tick()[0]

    assert len(kit.sent) == sent
    assert decision.reason == ("ready-without-preceding-limit" if not sent else decision.reason)
