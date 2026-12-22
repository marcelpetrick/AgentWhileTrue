# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""One daemon answer serves every session of a profile and account, each revalidated."""

import hashlib

import pytest

from agent_while_true import codex_daemon_quota as daemon
from agent_while_true.quota import Availability

WINDOW = {"usedPercent": 12, "windowDurationMins": 300, "resetsAt": 1800000000}
RESPONSE = {
    "accountId": "fixture-account",
    "ordinaryUsageAllowed": True,
    "rateLimits": {"limitId": "codex", "primary": WINDOW},
}


@pytest.fixture
def sessions(tmp_path, monkeypatch):
    for pid in (1, 2, 3):
        (tmp_path / str(pid)).mkdir()
        (tmp_path / str(pid) / "environ").write_bytes(f"CODEX_HOME={tmp_path}/home\0".encode())
    key = hashlib.sha256(b"codex-account\0fixture-account").hexdigest()
    monkeypatch.setattr(daemon, "PROC", tmp_path)
    monkeypatch.setattr(daemon, "read_start_time", lambda pid: pid * 10)
    monkeypatch.setattr(daemon, "codex_account_key", lambda **kwargs: key)
    return tmp_path


def test_a_silent_daemon_costs_one_timeout_for_all_sessions(sessions, monkeypatch) -> None:
    clock = [0.0]
    calls = []

    def silent(home):
        calls.append(home)
        clock[0] += 5.0
        raise OSError("timeout")

    monkeypatch.setattr(daemon.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(daemon, "read_daemon_quota", silent)
    source = daemon.CodexDaemonSource()
    for pid in (1, 2, 3):
        assert source.snapshot(pid=pid).availability is Availability.UNKNOWN
    assert len(calls) == 1
    assert clock[0] == 5.0


def test_a_shared_answer_still_needs_each_sessions_own_identity(sessions, monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(daemon, "read_daemon_quota", lambda home: calls.append(home) or RESPONSE)
    source = daemon.CodexDaemonSource()
    first = source.snapshot(pid=1)
    assert first.availability is Availability.AVAILABLE
    assert source.snapshot(pid=2) == first
    # PID 2 is replaced between the lookup and the re-check of a cache hit.
    starts = iter([20, 21])
    monkeypatch.setattr(daemon, "read_start_time", lambda pid: next(starts))
    assert source.snapshot(pid=2).availability is Availability.UNKNOWN
    assert len(calls) == 1


def test_another_profile_never_uses_the_shared_answer(sessions, monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(daemon, "read_daemon_quota", lambda home: calls.append(home) or RESPONSE)
    (sessions / "2" / "environ").write_bytes(f"CODEX_HOME={sessions}/other\0".encode())
    source = daemon.CodexDaemonSource()
    source.snapshot(pid=1)
    source.snapshot(pid=2)
    assert calls == [sessions / "home", sessions / "other"]
