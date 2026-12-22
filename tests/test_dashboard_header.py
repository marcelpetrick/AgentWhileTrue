# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The header tells the truth: who waits, what is paused, and how old a status is."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from agent_while_true import cli, ui
from agent_while_true.config import Config, Mode, Policy
from agent_while_true.lock import SingleInstanceLock
from agent_while_true.service_health import HealthState, ProviderHealth
from agent_while_true.states import SessionState
from tests import harness
from tests.test_ui_rendered_dashboard import _codex

NOW = datetime(2026, 9, 5, 20, 0, tzinfo=UTC)
FULL_AUTO = Config(mode=Mode.AUTO, policy=Policy(allow_codex_auto_resume=True))


def _toggles(width: int, config: Config = FULL_AUTO, *, paused: bool = False) -> str:
    waiting = replace(_codex(), state=SessionState.APPROVAL_PENDING)
    frame = ui.render_status(
        [waiting] * 12, now=NOW, config=config, width=width, auto_yes=True, paused=paused
    )
    return next(line for line in frame.splitlines() if "[y]" in line)


@pytest.mark.parametrize("paused", [False, True])
@pytest.mark.parametrize("mode", list(Mode))
@pytest.mark.parametrize("width", [120, 125, 130, 141, 145, 150, 168])
def test_the_waiting_count_is_never_cut_off(width: int, mode: Mode, paused: bool) -> None:
    line = _toggles(width, replace(FULL_AUTO, mode=mode), paused=paused)
    assert "waiting for approval: 12 " in line
    assert len(line) == width


def test_the_explanation_goes_first_and_the_switch_names_last() -> None:
    assert "ON - approves all but dangerous" in _toggles(150)
    narrower = _toggles(125)
    assert "[A] auto-resume on limit: ON (Claude + Codex)" in narrower
    assert "[y] auto-yes on permission prompts: ON   waiting" in narrower
    assert "[A]ON [y]ON/inert cap:ON/inert   waiting" in _toggles(120, paused=True)


def test_a_paused_dashboard_calls_auto_yes_inert() -> None:
    assert "auto-yes on permission prompts: ON, inert: paused" in _toggles(168, paused=True)
    assert "[y]ON/inert" in _toggles(100, paused=True)
    assert "[y]ON " in _toggles(100)


def test_pressing_y_while_paused_says_nothing_is_answered(tmp_path: Path) -> None:
    kit = harness.build(tmp_path, mode=Mode.AUTO)
    lock = SingleInstanceLock.in_directory(tmp_path / "runtime")
    lock.acquire()
    config = kit.supervisor.config
    try:
        paused = cli._auto_yes_note(kit.supervisor, True, config, lock, paused=True)
        running = cli._auto_yes_note(kit.supervisor, True, config, lock)
    finally:
        lock.release()
    assert paused == "auto-yes on, but paused: nothing is answered (s resumes)"
    assert "are answered" in running


@pytest.mark.parametrize(("age", "role"), [(5, "healthy"), (5000, "warning")])
def test_a_stale_service_status_is_not_painted_healthy(age: int, role: str) -> None:
    checked = NOW - timedelta(seconds=age)
    health = {
        name: ProviderHealth(name, HealthState.ONLINE, "", checked)
        for name in ("openai", "anthropic")
    }
    frame = ui.render_status(
        [], now=NOW, config=Config(), width=168, color=True, theme="dark", service_health=health
    )
    [line] = [line for line in frame.splitlines() if "services=" in line]
    assert line.startswith(ui._PALETTES["dark"][role])
