# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The safety scenarios are assertions, not demonstrations.

Section 40 of the vision lists the situations that must be exercised; this test
fails the build if any of them stops holding.
"""

import io
from pathlib import Path

import pytest

from agent_while_true import simulate
from agent_while_true.cli import EXIT_ERROR, EXIT_OK, main
from agent_while_true.fsm import HIBERNATE_MESSAGE, whip_keystrokes


@pytest.mark.parametrize("name", sorted(simulate.SCENARIOS))
def test_every_scenario_holds(name: str, tmp_path: Path) -> None:
    result = simulate.run(name, tmp_path)
    assert result.passed, result.render()


def test_the_happy_path_actually_sends_something(tmp_path: Path) -> None:
    # A suite of scenarios that all pass by never typing would prove nothing.
    result = simulate.run("reset-and-resume", tmp_path)
    assert result.sent == [(simulate.SESSION, "\r")]


def test_daemon_quota_requires_bound_explicit_allowance(tmp_path: Path) -> None:
    result = simulate.run("codex-daemon-quota-gate", tmp_path)
    assert result.passed, result.render()
    assert len(result.steps) == 4
    assert result.steps[0].decision_reason == "all-conditions-met"
    assert all(step.decision_reason != "all-conditions-met" for step in result.steps[1:])
    # Policy authorization is not permission to skip supervisor revalidation.
    assert result.sent == []


#: The only scenarios that are supposed to type, and exactly what they type.
TALKATIVE = {
    "claude-approval-capture-boundary": [(simulate.SESSION, "\r")],
    "claude-unanalyzable-command-approval": [(simulate.SESSION, "\r")],
    "claude-scroll-hint-approval": [(simulate.SESSION, "\r")],
    "claude-report-hint-approval": [(simulate.SESSION, "\r")],
    "run-activity": [(simulate.SESSION, "\r")] * 3,
    "reset-and-resume": [(simulate.SESSION, "\r")],
    "budget-renewal": [(simulate.SESSION, "\r")],
    "reset-delayed-90s": [(simulate.SESSION, "\r")],
    "continue-still-blocked": [(simulate.SESSION, "\r")],
    "duplicate-prompt": [(simulate.SESSION, "\r")],
    "wait-menu-gauge-says-available": [(simulate.SESSION, "\x1b[B\r")],
    "claude-wait-agent-panel": [(simulate.SESSION, "\x1b[B\r")],
    # Auto-yes switched on by the operator answers one exact permission menu.
    "auto-yes-answers-once": [(simulate.SESSION, "\r")],
    "auto-yes-on-at-start": [(simulate.SESSION, "\r")],
    "auto-yes-leaves-dangerous-commands": [(simulate.SESSION, "\r")],
    "codex-auto-yes-answers-once": [(simulate.SESSION, "\r")],
    "codex-capacity-recovery": [(simulate.SESSION, "\x1b[200~continue\x1b[201~\r")],
    "codex-transient-recovery": [
        (simulate.SESSION, "\x1b[200~continue\x1b[201~\r"),
        (simulate.SESSION, "\x1b[200~continue\x1b[201~\r"),
    ],
    # Codex's usage notice after a cleared limit does not hide the continuation.
    "codex-usage-notice": [(simulate.SESSION, "\x1b[200~continue\x1b[201~\r")],
    "claude-timed-resume": [(simulate.SESSION, "\x1b[200~continue\x1b[201~\r")],
    # A 5-hour banner first seen after its bare 2pm reset is not moved to tomorrow.
    "claude-five-hour-late-sighting": [(simulate.SESSION, "\x1b[200~continue\x1b[201~\r")],
    # Claude 2.1.341's "enter to continue" affordance gets one bare Enter.
    "claude-reset-enter": [(simulate.SESSION, "\r")],
    # Full-auto keeps the current model on Codex's switch dialog, once.
    "codex-keeps-model": [(simulate.SESSION, "\x1b[B\r")],
    "whip-waits-for-draft": [(simulate.SESSION, "\x1b[200~Keep going.\x1b[201~\r")],
    "hibernate-skips-menus": [(simulate.SESSION, whip_keystrokes(HIBERNATE_MESSAGE))],
    # An answered box that stays gets exactly one more Enter, never a third.
    "auto-yes-resends-once": [(simulate.SESSION, "\r"), (simulate.SESSION, "\r")],
    # A failed screen read between two scans does not re-arm the answered box.
    "unread-screen-changes-nothing": [(simulate.SESSION, "\r")],
}


def test_capacity_recovery_requires_sustained_activity(tmp_path: Path) -> None:
    result = simulate.run("codex-capacity-recovery", tmp_path)
    assert result.passed, result.render()
    assert [step.sent for step in result.steps] == [0, 1, 1, 1]
    assert result.steps[-1].decision_reason == "capacity-recovery-verified"


def test_capacity_refusals_cover_modes_and_quota(tmp_path: Path) -> None:
    result = simulate.run("codex-capacity-refusals", tmp_path)
    assert result.passed, result.render()
    assert len(result.steps) == 8
    assert result.sent == []


#: Every case named by vision section 40 stays tied to an executable scenario.
VISION_40_CASES = {
    "limit reached": "reset-and-resume",
    "reset after 30 seconds": "reset-and-resume",
    "reset delayed by 90 seconds": "reset-delayed-90s",
    "weekly limit still active": "weekly-limit-still-blocked",
    "provider API unavailable": "provider-unavailable",
    "prompt changed": "prompt-changed-before-send",
    "terminal closed": "terminal-closed",
    "process restarted": "process-restarted",
    "PID reused": "pid-reused",
    "session replaced": "session-replaced",
    "laptop suspend": "suspend-across-reset",
    "duplicate event": "duplicate-prompt",
    "watcher crash": "crash-recovery",
    "continue fails": "continue-still-blocked",
    "continue succeeds": "reset-and-resume",
    "unknown menu": "unknown-menu",
    "paid credits prompt": "paid-credits-prompt",
    "model downgrade prompt": "model-downgrade-prompt",
}


def test_every_other_scenario_stays_silent(tmp_path: Path) -> None:
    for name in simulate.SCENARIOS:
        expected = TALKATIVE.get(name, [])
        assert simulate.run(name, tmp_path).sent == expected, name


def test_scenarios_are_documented() -> None:
    for name, description in simulate.catalogue():
        assert description, name
        assert name in simulate.SCENARIOS


def test_every_vision_40_case_has_a_registered_scenario() -> None:
    assert len(VISION_40_CASES) == 18
    assert set(VISION_40_CASES.values()) <= set(simulate.SCENARIOS)


def test_cli_lists_scenarios() -> None:
    out = io.StringIO()
    assert main(["simulate"], stream=out) == EXIT_OK
    assert "agent-exited" in out.getvalue()


def test_cli_runs_one_scenario() -> None:
    out = io.StringIO()
    assert main(["simulate", "agent-exited"], stream=out) == EXIT_OK
    assert "result     PASS" in out.getvalue()
    assert "DANGER 2" in out.getvalue()


def test_cli_runs_them_all() -> None:
    out = io.StringIO()
    assert main(["simulate", "--all"], stream=out) == EXIT_OK
    assert out.getvalue().count("PASS") == len(simulate.SCENARIOS)


def test_cli_rejects_an_unknown_scenario() -> None:
    out = io.StringIO()
    assert main(["simulate", "no-such-thing"], stream=out) == EXIT_ERROR
