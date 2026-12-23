# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A safety scenario fails once the guard it is named after stops holding.

Each world must be one regression away from typing; a screen that nothing would
answer anyway proves no guard.
"""

from dataclasses import replace
from pathlib import Path

import pytest

from agent_while_true import policy, simulate
from agent_while_true.config import Config
from agent_while_true.fsm import Supervisor
from agent_while_true.providers import claude
from agent_while_true.providers.base import PromptKind
from agent_while_true.quota import Availability, QuotaSnapshot


def _without(monkeypatch: pytest.MonkeyPatch, *names: str) -> None:
    kept = tuple(check for check in policy._CONDITIONS if check.__name__ not in names)
    assert len(kept) == len(policy._CONDITIONS) - len(names)
    monkeypatch.setattr(policy, "_CONDITIONS", kept)


def _treat_every_foreground_as_the_agent(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        simulate._Processes,
        "shell",
        lambda self, pid: self.table.setdefault(pid, self.table[simulate.AGENT_PID]),
    )


def test_provider_unavailable_depends_on_the_quota(tmp_path: Path, monkeypatch) -> None:
    def guessed(provider: str, source: str, note: str) -> QuotaSnapshot:
        return QuotaSnapshot(provider, Availability.EXHAUSTED, source, observed_at=simulate.START)

    monkeypatch.setattr(simulate, "unknown", guessed)
    result = simulate.run("provider-unavailable", tmp_path)
    assert not result.passed, result.render()
    assert result.sent


def test_pid_reused_depends_on_the_identity_check(tmp_path: Path, monkeypatch) -> None:
    _without(monkeypatch, "_check_same_process")
    monkeypatch.setattr(Supervisor, "_live_process_drift", lambda self, session: "")
    result = simulate.run("pid-reused", tmp_path)
    assert not result.passed
    assert result.sent


@pytest.mark.parametrize("name", ["agent-exited", "suspend-across-reset"])
def test_a_shell_scenario_depends_on_noticing_the_shell(
    tmp_path: Path, monkeypatch, name: str
) -> None:
    _treat_every_foreground_as_the_agent(monkeypatch)
    result = simulate.run(name, tmp_path)
    assert not result.passed
    assert result.sent


def test_stale_banner_depends_on_the_banner_being_out_of_view(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(simulate, "STALE_BANNER_ROWS", 0)
    result = simulate.run("stale-banner", tmp_path)
    assert not result.passed
    assert result.sent


def test_codex_needs_opt_in_depends_on_the_opt_in(tmp_path: Path, monkeypatch) -> None:
    _without(monkeypatch, "_check_action_policy")
    assert not Config().policy.allow_codex_auto_resume
    result = simulate.run("codex-needs-opt-in", tmp_path)
    assert not result.passed
    assert result.sent


def test_the_reread_scenario_depends_on_an_unread_screen_being_unread(
    tmp_path: Path, monkeypatch
) -> None:
    original = Supervisor.observe

    def trusting(self, ref, *, now=None):
        seen = original(self, ref, now=now)
        if seen.recognition is None and seen.provider is not None:
            blank = seen.provider.recognise([], now=seen.at)
            return replace(seen, screen_read=True, recognition=blank)
        return seen

    monkeypatch.setattr(Supervisor, "observe", trusting)
    assert not simulate.run("unread-screen-changes-nothing", tmp_path).passed


@pytest.mark.parametrize("name", ["self-healing-provider", "armed-wait-is-left-alone"])
def test_a_provider_wait_scenario_depends_on_recognising_the_wait(
    tmp_path: Path, monkeypatch, name: str
) -> None:
    kept = tuple(item for item in claude.PATTERNS if item.kind is not PromptKind.SELF_HEALING)
    assert len(kept) < len(claude.PATTERNS)
    monkeypatch.setattr(claude, "PATTERNS", kept)
    assert not simulate.run(name, tmp_path).passed


def test_standby_reclaim_depends_on_noticing_the_shell(tmp_path: Path, monkeypatch) -> None:
    _treat_every_foreground_as_the_agent(monkeypatch)
    assert not simulate.run("standby-reclaim-identity", tmp_path).passed
