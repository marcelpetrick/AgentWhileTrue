# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Limits reported in different open rollouts of one Codex process all count."""

from pathlib import Path

import pytest

from agent_while_true import quota
from agent_while_true.quota import Availability, CodexRolloutSource, QuotaSnapshot
from tests.test_quota import _attach_rollouts
from tests.test_quota_codex_limits_and_accounts import (  # noqa: F401 - clock is a fixture
    NOW,
    PAST,
    _event,
    _rollout,
    clock,
)


def _snapshot(tmp_path: Path, monkeypatch, *rollouts: str) -> QuotaSnapshot:
    """Quota of one process that holds a rollout open for each given text."""
    home = tmp_path / "codex"
    first = _rollout(home, "account", rollouts[0])
    paths = [first]
    for number, text in enumerate(rollouts[1:]):
        paths.append(first.with_name(f"rollout-b{number}.jsonl"))
        paths[-1].write_text(text)
    proc = tmp_path / "proc"
    _attach_rollouts(proc, 123, *paths, codex_home=home)
    monkeypatch.setattr(quota, "PROC", proc)
    return CodexRolloutSource().snapshot(pid=123)


def test_a_spent_limit_in_another_open_rollout_still_blocks(tmp_path, monkeypatch) -> None:
    snapshot = _snapshot(
        tmp_path, monkeypatch, _event("20:50:00", 100), _event("20:51:00", 0, limit="other")
    )
    assert snapshot.availability is Availability.EXHAUSTED
    assert snapshot.exhausted_scopes == {"session"}
    assert snapshot.next_reset is not None
    # The age is still that of the process's newest report.
    assert not snapshot.is_stale(NOW, 9 * 60.0)


def test_a_passed_reset_in_another_open_rollout_is_unconfirmed(tmp_path, monkeypatch) -> None:
    snapshot = _snapshot(
        tmp_path,
        monkeypatch,
        _event("20:50:00", 100, reset=PAST),
        _event("20:51:00", 0, limit="other"),
    )
    assert snapshot.availability is Availability.UNKNOWN
    assert snapshot.note == "reset-not-confirmed"


@pytest.mark.parametrize("newest_first", [True, False])
@pytest.mark.parametrize(
    ("older", "newer", "expected"),
    [(100, 3, Availability.AVAILABLE), (3, 100, Availability.EXHAUSTED)],
)
def test_the_newest_report_of_one_limit_counts_in_whichever_rollout(
    tmp_path, monkeypatch, older, newer, expected, newest_first
) -> None:
    rollouts = [_event("20:50:00", older), _event("20:51:00", newer)]
    if newest_first:
        rollouts.reverse()
    # A third rollout holds the newest event, so neither report is in that file.
    snapshot = _snapshot(tmp_path, monkeypatch, *rollouts, _event("20:52:00", 0, limit="other"))
    assert snapshot.availability is expected


@pytest.mark.parametrize("at", ["22:00:00", None])
def test_a_future_or_undated_report_never_replaces_a_dated_one(tmp_path, monkeypatch, at) -> None:
    snapshot = _snapshot(
        tmp_path,
        monkeypatch,
        _event(at, 0),
        _event("20:50:00", 100),
        _event("20:51:00", 0, limit="other"),
    )
    assert snapshot.availability is Availability.EXHAUSTED
    assert not snapshot.is_stale(NOW)
