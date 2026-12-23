# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A quota window that is present but unreadable never leaves the answer AVAILABLE."""

import json
from pathlib import Path

import pytest

from agent_while_true import quota
from agent_while_true.quota import Availability, ClaudeStatuslineSource, CodexRolloutSource

UNREADABLE = ["broken", [], {}, {"used_percent": None, "window_minutes": 10080}]


@pytest.fixture(autouse=True)
def _no_real_processes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The invented PIDs may exist on this machine and hold real rollouts open."""
    monkeypatch.setattr(quota, "PROC", tmp_path / "no-processes")


def _codex(tmp_path: Path, monkeypatch, primary: object, secondary: object) -> quota.QuotaSnapshot:
    rollout = tmp_path / "rollout.jsonl"
    limits = {"limit_id": "codex", "primary": primary, "secondary": secondary}
    event = {"timestamp": "2026-09-05T20:50:00Z", "payload": {"rate_limits": limits}}
    rollout.write_text(json.dumps(event) + "\n")
    monkeypatch.setattr(quota, "find_codex_rollout", lambda pid: rollout)
    return CodexRolloutSource().snapshot(pid=1)


@pytest.mark.parametrize("window", UNREADABLE)
def test_codex_unreadable_window_beside_a_healthy_one_is_unknown(
    tmp_path, monkeypatch, window
) -> None:
    healthy = {"used_percent": 20, "window_minutes": 300}
    first = _codex(tmp_path, monkeypatch, healthy, window)
    assert first.availability is Availability.UNKNOWN
    assert [item.scope for item in first.windows] == ["session"]
    assert _codex(tmp_path, monkeypatch, window, healthy).availability is Availability.UNKNOWN


@pytest.mark.parametrize("window", UNREADABLE)
def test_codex_unreadable_window_keeps_a_spent_one_exhausted(tmp_path, monkeypatch, window) -> None:
    snapshot = _codex(tmp_path, monkeypatch, {"used_percent": 100}, window)
    assert snapshot.availability is Availability.EXHAUSTED


def test_codex_null_window_means_not_reported(tmp_path, monkeypatch) -> None:
    snapshot = _codex(tmp_path, monkeypatch, {"used_percent": 20}, None)
    assert snapshot.availability is Availability.AVAILABLE


def test_a_newer_half_readable_event_is_not_replaced_by_an_older_complete_one(
    tmp_path, monkeypatch
) -> None:
    rollout = tmp_path / "rollout.jsonl"
    healthy = {"used_percent": 20}
    lines = [
        {
            "timestamp": f"2026-09-05T20:5{minute}:00Z",
            "payload": {"rate_limits": {"primary": healthy, "secondary": secondary}},
        }
        for minute, secondary in ((0, healthy), (1, "broken"))
    ]
    rollout.write_text("".join(json.dumps(line) + "\n" for line in lines))
    monkeypatch.setattr(quota, "find_codex_rollout", lambda pid: rollout)
    assert CodexRolloutSource().snapshot(pid=1).availability is Availability.UNKNOWN


def _claude(tmp_path: Path, **windows: object) -> quota.QuotaSnapshot:
    path = tmp_path / "claude.json"
    path.write_text(json.dumps({"source": "claude", "updated_at": 1788641342, **windows}))
    return ClaudeStatuslineSource(path).snapshot()


@pytest.mark.parametrize("scope", ["seven_day", "seven_day_opus"])
@pytest.mark.parametrize("window", ["broken", [], {}, {"resets_at": 1788674400}])
def test_claude_unreadable_window_is_unknown_unless_another_is_spent(
    tmp_path, scope, window
) -> None:
    healthy = _claude(tmp_path, five_hour={"used_percentage": 20}, **{scope: window})
    assert healthy.availability is Availability.UNKNOWN
    assert healthy.note == "unreadable-window"
    spent = _claude(tmp_path, five_hour={"used_percentage": 100}, **{scope: window})
    assert spent.availability is Availability.EXHAUSTED


def test_claude_null_window_means_not_reported(tmp_path) -> None:
    snapshot = _claude(tmp_path, five_hour={"used_percentage": 20}, seven_day_opus=None)
    assert snapshot.availability is Availability.AVAILABLE
