# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Codex quota keeps every limit, its producing account and a plausible clock apart."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from agent_while_true import quota
from agent_while_true.quota import Availability, CodexRolloutSource

NOW = datetime(2026, 9, 5, 21, 0, tzinfo=UTC)
LATER = int((NOW + timedelta(hours=1)).timestamp())
PAST = int((NOW - timedelta(minutes=1)).timestamp())
#: A kernel start-time counter far ahead of every login file written here.
AFTER_LOGIN = 10**12


@pytest.fixture(autouse=True)
def clock(monkeypatch) -> list[datetime]:
    moment = [NOW]

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return moment[0]

    monkeypatch.setattr(quota, "datetime", Clock)
    monkeypatch.setattr(quota, "read_start_time", lambda pid: AFTER_LOGIN + pid)
    monkeypatch.setattr(quota, "_TAIL_CACHE", {})
    return moment


def _event(
    at: str | None, used: float, *, limit: object = "codex", reset: int | None = LATER, **extra
) -> str:
    primary = {"used_percent": used, "window_minutes": 300, "resets_at": reset}
    event: dict = {"payload": {"rate_limits": {"limit_id": limit, "primary": primary, **extra}}}
    if at is not None:
        event["timestamp"] = f"2026-09-05T{at}Z"
    return json.dumps(event) + "\n"


def _login(home: Path, account: str) -> None:
    auth = home / "auth.json"
    auth.write_text(json.dumps({"tokens": {"account_id": account}}))
    auth.chmod(0o600)


def _rollout(home: Path, account: str, *lines: str) -> Path:
    path = home / "sessions" / "rollout-a.jsonl"
    path.parent.mkdir(parents=True)
    _login(home, account)
    path.write_text("".join(lines))
    return path


def _source(monkeypatch, *rollouts: Path) -> CodexRolloutSource:
    monkeypatch.setattr(quota, "find_codex_rollout", dict(enumerate(rollouts, start=1)).get)
    # The invented PIDs may exist on this machine; only the given files count.
    monkeypatch.setattr(quota, "_find_codex_rollouts", lambda pid: ())
    return CodexRolloutSource()


# -- several limits in one rollout -------------------------------------------


def test_a_healthy_event_for_another_limit_does_not_hide_a_spent_one(tmp_path, monkeypatch) -> None:
    lines = (_event("20:50:00", 100), _event("20:50:01", 0, limit="other"))
    snapshot = _source(monkeypatch, _rollout(tmp_path, "a", *lines)).snapshot(pid=1)
    assert snapshot.availability is Availability.EXHAUSTED
    assert snapshot.exhausted_scopes == {"session"}
    assert snapshot.next_reset == datetime.fromtimestamp(LATER, tz=UTC)
    assert snapshot.observed_at == datetime(2026, 9, 5, 20, 50, 1, tzinfo=UTC)


def test_a_spent_limit_counts_only_until_a_newer_event_of_its_own(tmp_path, monkeypatch) -> None:
    lines = (
        _event("20:50:00", 100),
        _event("20:50:01", 3),
        _event("20:50:02", 0, limit="other"),
    )
    snapshot = _source(monkeypatch, _rollout(tmp_path, "a", *lines)).snapshot(pid=1)
    assert snapshot.availability is Availability.AVAILABLE
    assert [window.used_percent for window in snapshot.windows] == [0.0]


def test_the_cached_tail_still_notices_a_passed_reset(tmp_path, monkeypatch, clock) -> None:
    lines = (_event("20:50:00", 100), _event("20:50:01", 0, limit="other"))
    source = _source(monkeypatch, _rollout(tmp_path, "a", *lines))
    assert source.snapshot(pid=1).availability is Availability.EXHAUSTED
    clock[0] = datetime.fromtimestamp(LATER, tz=UTC)
    assert source.snapshot(pid=1).availability is Availability.UNKNOWN


def test_the_newest_event_is_never_cleared_by_its_own_reset(tmp_path, monkeypatch) -> None:
    lines = (_event("20:50:00", 0, limit="other"), _event("20:50:01", 100, reset=PAST))
    snapshot = _source(monkeypatch, _rollout(tmp_path, "a", *lines)).snapshot(pid=1)
    assert snapshot.availability is Availability.EXHAUSTED


def test_a_spent_limit_without_a_known_reset_keeps_counting(tmp_path, monkeypatch) -> None:
    lines = (_event("20:50:00", 100, reset=None), _event("20:50:01", 0, limit="other"))
    snapshot = _source(monkeypatch, _rollout(tmp_path, "a", *lines)).snapshot(pid=1)
    assert snapshot.availability is Availability.EXHAUSTED


@pytest.mark.parametrize(
    ("reset", "expected"),
    [(LATER, Availability.EXHAUSTED), (PAST, Availability.UNKNOWN)],
)
def test_a_reached_limit_without_a_full_window_waits_for_its_windows(
    tmp_path, monkeypatch, reset, expected
) -> None:
    reached = _event("20:50:00", 98, reset=reset, rate_limit_reached_type="usage_limit")
    lines = (reached, _event("20:50:01", 0, limit="other"))
    snapshot = _source(monkeypatch, _rollout(tmp_path, "a", *lines)).snapshot(pid=1)
    assert snapshot.availability is expected
    exhausted = expected is Availability.EXHAUSTED
    assert snapshot.note == ("usage_limit" if exhausted else "reset-not-confirmed")


def test_an_unreadable_window_of_another_limit_is_not_available(tmp_path, monkeypatch) -> None:
    lines = (_event("20:50:00", 1, secondary="broken"), _event("20:50:01", 0, limit="other"))
    snapshot = _source(monkeypatch, _rollout(tmp_path, "a", *lines)).snapshot(pid=1)
    assert snapshot.availability is Availability.UNKNOWN


def test_an_undated_event_never_outranks_a_dated_one_for_its_limit(tmp_path, monkeypatch) -> None:
    lines = (_event("20:50:00", 1), _event(None, 100))
    snapshot = _source(monkeypatch, _rollout(tmp_path, "a", *lines)).snapshot(pid=1)
    assert snapshot.availability is Availability.AVAILABLE


def test_limits_are_shared_only_under_their_own_identity(tmp_path, monkeypatch) -> None:
    both = _rollout(
        tmp_path / "a", "a", _event("20:50:00", 100), _event("20:50:01", 0, limit="other")
    )
    other = _rollout(tmp_path / "b", "a", _event("20:49:00", 5, limit="other"))
    source = _source(monkeypatch, both, other)
    assert source.snapshot(pid=1).availability is Availability.EXHAUSTED
    shared = source.snapshot(pid=2)
    assert shared.availability is Availability.AVAILABLE
    assert shared.windows[0].used_percent == 0.0


# -- the producing account ---------------------------------------------------


def test_a_login_switch_never_relabels_the_old_accounts_quota(tmp_path, monkeypatch) -> None:
    home = tmp_path / "a"
    first = _rollout(home, "account-a", _event("20:50:00", 1))
    second = _rollout(tmp_path / "b", "account-b", _event("20:45:00", 100))
    source = _source(monkeypatch, first, second)
    own = source.snapshot(pid=1)
    _login(home, "account-b")
    assert source.snapshot(pid=1) == own
    assert source.snapshot(pid=2).availability is Availability.EXHAUSTED
    # The switched session must not receive the other account's sample either,
    # and logging back in does not tell which account produced later events.
    _login(home, "account-a")
    first.write_text(_event("20:55:00", 7))
    source.snapshot(pid=1)
    third = _rollout(tmp_path / "c", "account-a", _event("20:40:00", 100))
    monkeypatch.setattr(quota, "find_codex_rollout", {3: third}.get)
    assert source.snapshot(pid=3).observed_at == datetime(2026, 9, 5, 20, 50, tzinfo=UTC)


def test_a_new_process_under_a_reused_pid_is_pinned_afresh(tmp_path, monkeypatch) -> None:
    home = tmp_path / "a"
    first = _rollout(home, "account-a", _event("20:50:00", 1))
    second = _rollout(tmp_path / "b", "account-b", _event("20:45:00", 100))
    source = _source(monkeypatch, first, second)
    source.snapshot(pid=1)
    _login(home, "account-b")
    first.write_text(_event("20:58:00", 2))
    monkeypatch.setattr(quota, "read_start_time", lambda pid: AFTER_LOGIN + 999)
    source.snapshot(pid=1)
    assert source.snapshot(pid=2).observed_at == datetime(2026, 9, 5, 20, 58, tzinfo=UTC)


def test_a_vanished_process_keeps_its_own_unshared_quota(tmp_path, monkeypatch) -> None:
    def gone(pid: int) -> int:
        raise quota.ProcessGoneError(str(pid))

    source = _source(monkeypatch, _rollout(tmp_path, "a", _event("20:50:00", 1)))
    monkeypatch.setattr(quota, "read_start_time", gone)
    assert source.snapshot(pid=1).availability is Availability.AVAILABLE
    assert source._account_snapshots == {}


# -- a clock that ran ahead --------------------------------------------------


def test_a_future_event_never_blocks_other_sessions_of_the_account(tmp_path, monkeypatch) -> None:
    ahead = _rollout(tmp_path / "a", "a", _event("22:00:00", 1))
    current = _rollout(tmp_path / "b", "a", _event("20:59:00", 2))
    source = _source(monkeypatch, ahead, current)
    assert source.snapshot(pid=1).is_stale(NOW)
    assert not source.snapshot(pid=2).is_stale(NOW)
    # It is not answered with another session's quota: which is newer is unknown.
    assert source.snapshot(pid=1).is_stale(NOW)


def test_a_shared_sample_is_dropped_when_the_clock_is_set_back(
    tmp_path, monkeypatch, clock
) -> None:
    ahead = _rollout(tmp_path / "a", "a", _event("22:00:00", 1))
    current = _rollout(tmp_path / "b", "a", _event("20:59:00", 2))
    source = _source(monkeypatch, ahead, current)
    clock[0] = NOW + timedelta(hours=1)
    source.snapshot(pid=1)
    clock[0] = NOW
    assert not source.snapshot(pid=2).is_stale(NOW)


def test_events_after_a_corrected_clock_win_in_their_own_rollout(tmp_path, monkeypatch) -> None:
    lines = (_event("22:00:00", 1), _event("20:59:00", 100))
    rollout = _rollout(tmp_path, "a", *lines)
    snapshot = _source(monkeypatch, rollout).snapshot(pid=1)
    assert snapshot.availability is Availability.EXHAUSTED
    assert not snapshot.is_stale(NOW)


def test_a_future_event_written_last_never_revives_an_older_sample(tmp_path, monkeypatch) -> None:
    lines = (_event("20:59:00", 1), _event("22:00:00", 100))
    snapshot = _source(monkeypatch, _rollout(tmp_path, "a", *lines)).snapshot(pid=1)
    assert snapshot.availability is Availability.EXHAUSTED
    assert snapshot.is_stale(NOW)


def test_a_future_event_of_another_limit_does_not_become_the_answer(tmp_path, monkeypatch) -> None:
    lines = (_event("22:00:00", 1, limit="other"), _event("20:59:00", 2))
    snapshot = _source(monkeypatch, _rollout(tmp_path, "a", *lines)).snapshot(pid=1)
    assert snapshot.availability is Availability.AVAILABLE
    assert not snapshot.is_stale(NOW)
