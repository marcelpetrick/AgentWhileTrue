# SPDX-FileCopyrightText: 2026 Marcel Petrick
# SPDX-License-Identifier: GPL-3.0-or-later
"""A new limit gets its own date, a stuck dialog its report, a "no" its respect."""

from datetime import timedelta
from pathlib import Path

import pytest

from agent_while_true.config import Config, Mode
from agent_while_true.states import SessionState
from tests import screens
from tests.harness import build
from tests.test_codex_keep_model import DIALOG, _kit
from tests.test_codex_retry import COMPOSER, FIRST, START, setup_codex

TAB = "/Sessions/1"
CONTINUE = "\x1b[200~continue\x1b[201~\r"
TOMORROWS_LIMIT = ["▌ You've hit your usage limit. Try again at 10:30 PM.", "", COMPOSER]


def _log(tmp_path: Path) -> str:
    return (tmp_path / "agent-while-true.log").read_text(encoding="utf-8")


# -- dating a new banner ----------------------------------------------------


def test_a_different_limit_the_next_day_is_dated_from_its_own_sighting(tmp_path: Path) -> None:
    """The agent recovered and worked while nobody was watching."""
    kit, session = setup_codex(tmp_path)
    kit.supervisor.tick()
    kit.clock.advance(23 * 3600 + 600)
    kit.terminal.set_screen(TAB, TOMORROWS_LIMIT)
    kit.supervisor.tick()

    reset = START.replace(day=11, hour=22, minute=30, second=0)
    assert kit.sent == []
    assert session.reset_at == reset
    assert session.reset_first_seen == kit.clock.wall

    kit.clock.advance((reset - kit.clock.wall).total_seconds() + FIRST - 1)
    kit.supervisor.tick()
    assert kit.sent == []
    kit.clock.advance(1)
    kit.supervisor.tick()
    assert kit.sent == [(TAB, CONTINUE)]


def test_a_different_claude_limit_the_next_day_is_dated_from_its_own_sighting(
    tmp_path: Path,
) -> None:
    kit = build(tmp_path, now=START, config=Config(mode=Mode.AUTO))
    info = kit.inspector.add_claude(4242)

    def limit(clock: str) -> list[str]:
        assert any("8:10pm" in line for line in screens.CLAUDE_LIMIT_COMPOSER)
        return [line.replace("8:10pm", clock) for line in screens.CLAUDE_LIMIT_COMPOSER]

    ref = kit.terminal.add(TAB, shell_pid=100, foreground_pid=info.pid, screen=limit("9:52pm"))
    kit.supervisor.select(ref, info.identity, "claude", "synthetic")
    session = kit.supervisor.sessions[ref.key()]
    kit.supervisor.tick()
    assert session.reset_at == START.replace(minute=52, second=0)

    kit.clock.advance(23 * 3600 + 600)
    kit.terminal.set_screen(TAB, limit("10:30pm"))
    kit.supervisor.tick()

    assert kit.sent == []
    assert session.reset_at == START.replace(day=11, hour=22, minute=30, second=0)


def test_another_hint_for_the_same_reset_keeps_its_date(tmp_path: Path) -> None:
    # Codex auto-resume is off, so no saved episode can supply the date.
    kit, session = setup_codex(tmp_path, config=Config(mode=Mode.AUTO))
    kit.supervisor.tick()
    reset, first_seen = session.reset_at, session.reset_first_seen
    session.reset_prompt_key = "0" * 64

    # Past midnight the same clock read afresh would name the next evening.
    kit.clock.advance(3 * 3600)
    kit.supervisor.tick()

    assert session.reset_prompt_key != "0" * 64
    assert session.reset_at == reset
    assert session.reset_first_seen == first_seen
    assert kit.sent == []


# -- a model-switch dialog that outlives its keypress -----------------------


def test_a_stuck_dialog_without_a_limit_banner_is_reported_once(tmp_path: Path) -> None:
    kit, session = _kit(tmp_path, screen=DIALOG[7:])
    assert kit.supervisor.tick()[0].reason == "model-kept"
    assert session.observed_state == "LIMIT_WARNING"
    for _ in range(4):
        kit.clock.advance(4)
        decision = kit.supervisor.tick()[0]

    assert len(kit.sent) == 1
    assert decision.reason == "keep-model-unanswered"
    assert _log(tmp_path).count("reason=keep-model-unanswered") == 1


# -- a declined confirmation ------------------------------------------------


def _ask(tmp_path: Path):
    kit = build(tmp_path, mode=Mode.ASK)
    info = kit.inspector.add_claude(4242)
    menu = list(screens.CLAUDE_LIMIT_MENU_SHORTLY)
    ref = kit.terminal.add(TAB, shell_pid=100, foreground_pid=info.pid, screen=menu)
    kit.supervisor.select(ref, info.identity, "claude", "synthetic")
    asked: list[str] = []

    def decline(observation, decision) -> bool:
        asked.append(decision.idempotency_key)
        return False

    kit.supervisor.confirm = decline
    return kit, asked


def _tick(kit) -> str:
    kit.clock.advance(1)
    return kit.supervisor.tick()[0].reason


def test_a_declined_prompt_is_asked_about_once_per_appearance(tmp_path: Path) -> None:
    kit, asked = _ask(tmp_path)

    assert [_tick(kit) for _ in range(3)] == ["declined-by-user"] * 3
    assert len(asked) == 1
    assert _log(tmp_path).count("event=resume_declined_by_user") == 1

    kit.terminal.set_screen(TAB, list(screens.CLAUDE_ACTIVE))
    _tick(kit)
    kit.terminal.set_screen(TAB, list(screens.CLAUDE_LIMIT_MENU_SHORTLY))
    assert _tick(kit) == "declined-by-user"
    assert len(asked) == 2
    assert _log(tmp_path).count("event=resume_declined_by_user") == 2
    assert kit.sent == []


def test_a_failed_read_does_not_forget_the_declined_prompt(tmp_path: Path) -> None:
    kit, asked = _ask(tmp_path)
    _tick(kit)
    kit.terminal.set_screen(TAB, [])
    assert _tick(kit) == "screen-unreadable"
    kit.terminal.set_screen(TAB, list(screens.CLAUDE_LIMIT_MENU_SHORTLY))

    assert _tick(kit) == "declined-by-user"
    assert len(asked) == 1


def test_a_changed_prompt_is_a_new_question(tmp_path: Path) -> None:
    kit, asked = _ask(tmp_path)
    _tick(kit)
    kit.terminal.set_screen(TAB, list(screens.CLAUDE_LIMIT_MENU))
    _tick(kit)

    assert len(set(asked)) == 2


@pytest.mark.parametrize("mode", [Mode.ASK, Mode.AUTO])
def test_a_declined_prompt_binds_only_ask_mode(tmp_path: Path, mode: Mode) -> None:
    kit, asked = _ask(tmp_path)
    _tick(kit)
    kit.supervisor.config = Config(mode=mode, state_dir=tmp_path, runtime_dir=tmp_path / "runtime")
    _tick(kit)

    assert len(asked) == 1
    assert len(kit.sent) == (1 if mode is Mode.AUTO else 0)
    session = next(iter(kit.supervisor.sessions.values()))
    expected = SessionState.LIMIT_BLOCKED if mode is Mode.ASK else SessionState.CONTINUE_SENT
    assert session.state is expected


def test_the_new_date_is_never_earlier_than_the_known_reference(tmp_path: Path) -> None:
    """A date corroborated by the provider can lie ahead of the clock."""
    kit, session = setup_codex(tmp_path)
    kit.supervisor.tick()
    session.reset_first_seen = START + timedelta(days=1)
    kit.terminal.set_screen(TAB, TOMORROWS_LIMIT)
    kit.supervisor.tick()

    assert session.reset_at == START.replace(day=11, hour=22, minute=30, second=0)
    assert kit.sent == []
