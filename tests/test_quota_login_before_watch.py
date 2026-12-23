# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Codex quota is shared only by a process whose login is older than itself."""

import os
import time
from pathlib import Path

import pytest

from agent_while_true import quota
from agent_while_true.proc import read_start_time
from agent_while_true.quota import Availability
from tests.test_quota_codex_limits_and_accounts import (  # noqa: F401 - clock is a fixture
    _event,
    _login,
    _rollout,
    _source,
    clock,
)

HOUR = 3600.0


def _ticks(seconds_from_now: float) -> int:
    """The kernel start-time counter of a process started that far from now."""
    since_boot = time.clock_gettime(time.CLOCK_BOOTTIME) + seconds_from_now
    return int(since_boot * os.sysconf("SC_CLK_TCK"))


def _homes(tmp_path: Path) -> tuple[Path, Path]:
    first = _rollout(tmp_path / "a", "account-a", _event("20:50:00", 1))
    second = _rollout(tmp_path / "b", "account-b", _event("20:45:00", 100))
    return first, second


def test_a_login_switched_before_the_first_look_is_never_shared(tmp_path, monkeypatch) -> None:
    first, second = _homes(tmp_path)
    _login(tmp_path / "a", "account-b")
    source = _source(monkeypatch, first, second)
    starts = {1: _ticks(-HOUR), 2: _ticks(HOUR)}
    monkeypatch.setattr(quota, "read_start_time", starts.__getitem__)
    assert source.snapshot(pid=1).availability is Availability.AVAILABLE
    assert source.snapshot(pid=2).availability is Availability.EXHAUSTED


def test_a_login_file_put_back_with_its_old_date_is_still_a_change(tmp_path, monkeypatch) -> None:
    first, second = _homes(tmp_path)
    auth = tmp_path / "a" / "auth.json"
    _login(tmp_path / "a", "account-b")
    os.utime(auth, (1, 1))
    source = _source(monkeypatch, first, second)
    starts = {1: _ticks(-HOUR), 2: _ticks(HOUR)}
    monkeypatch.setattr(quota, "read_start_time", starts.__getitem__)
    source.snapshot(pid=1)
    assert source.snapshot(pid=2).availability is Availability.EXHAUSTED


def test_a_token_refresh_while_watched_keeps_the_account(tmp_path, monkeypatch) -> None:
    first = _rollout(tmp_path / "a", "account", _event("20:50:00", 1))
    second = _rollout(tmp_path / "b", "account", _event("20:45:00", 100))
    source = _source(monkeypatch, first, second)
    # Both logins are older than their processes when the watcher first looks.
    start = _ticks(HOUR)
    monkeypatch.setattr(quota, "read_start_time", lambda pid: start)
    source.snapshot(pid=1)
    source.snapshot(pid=2)
    os.utime(tmp_path / "b" / "auth.json", (time.time() + 2 * HOUR,) * 2)
    assert source.snapshot(pid=2).observed_at == source.snapshot(pid=1).observed_at


def test_a_login_that_vanishes_during_the_look_is_not_older(tmp_path) -> None:
    assert not quota._login_predates(tmp_path / "auth.json", _ticks(HOUR))


def test_the_start_of_a_real_process_is_placed_on_the_wall_clock(tmp_path) -> None:
    auth = tmp_path / "auth.json"
    auth.write_text("{}")
    assert not quota._login_predates(auth, read_start_time(os.getpid()))
    assert quota._login_predates(auth, _ticks(5))


@pytest.mark.parametrize("target_first", [True, False])
def test_a_login_link_pointed_elsewhere_counts_as_a_change(tmp_path, target_first: bool) -> None:
    """Swapping the link leaves the file it now names untouched."""
    target = tmp_path / "other.json"
    target.write_text("{}")
    time.sleep(0.1)
    start = _ticks(0)
    time.sleep(0.1)
    if target_first:
        (tmp_path / "auth.json").symlink_to(target)
        assert not quota._login_predates(tmp_path / "auth.json", start)
    else:
        assert quota._login_predates(target, start)
