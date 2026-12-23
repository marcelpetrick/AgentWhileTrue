# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Pins quota parsing boundaries, fail-closed notes and process-tree discovery limits."""

import json
import os
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

from agent_while_true import quota
from agent_while_true.codex_daemon_quota import CodexDaemonSource
from agent_while_true.quota import (
    Availability,
    ClaudeStatuslineSource,
    CodexRolloutSource,
    QuotaSnapshot,
    QuotaWindow,
)

NOW = datetime(2026, 9, 5, 20, 50, tzinfo=UTC)
DAY = 24 * 3600


@pytest.fixture(autouse=True)
def _fresh_tail_cache(monkeypatch) -> None:
    monkeypatch.setattr(quota, "_TAIL_CACHE", {})


@pytest.fixture(autouse=True)
def _no_real_processes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The invented PIDs may exist on this machine and hold real rollouts open."""
    monkeypatch.setattr(quota, "PROC", tmp_path / "no-processes")


def _limits(**overrides: object) -> dict:
    limits: dict = {
        "limit_id": "codex",
        "primary": {"used_percent": 20.0, "window_minutes": 300, "resets_at": 1788527587},
        "secondary": {"used_percent": 72.0, "window_minutes": 10080, "resets_at": 1788776333},
    }
    limits.update(overrides)
    return limits


def _event(timestamp: str | None = "2026-09-05T20:50:00Z", **overrides: object) -> dict:
    event: dict = {"type": "event_msg", "payload": {"rate_limits": _limits(**overrides)}}
    if timestamp is not None:
        event["timestamp"] = timestamp
    return event


def _line(event: dict) -> bytes:
    return json.dumps(event).encode() + b"\n"


# -- snapshot model ---------------------------------------------------------


def test_staleness_boundaries_are_inclusive_of_the_limits() -> None:
    snapshot = QuotaSnapshot("codex", Availability.AVAILABLE, "s", observed_at=NOW)
    assert snapshot.is_stale(NOW + timedelta(seconds=60), max_age=60) is False
    assert snapshot.is_stale(NOW + timedelta(seconds=61), max_age=60) is True
    assert snapshot.is_stale(NOW - timedelta(seconds=300)) is False
    assert snapshot.is_stale(NOW - timedelta(seconds=301)) is True


def test_unknown_carries_provider_source_and_note() -> None:
    assert quota.unknown("codex", "src", "why") == QuotaSnapshot(
        provider="codex", availability=Availability.UNKNOWN, source="src", note="why"
    )


def test_timestamps_reject_zero_and_keep_explicit_offsets() -> None:
    assert quota._timestamp(0) is None
    assert quota._timestamp(1) == datetime(1970, 1, 1, 0, 0, 1, tzinfo=UTC)
    assert quota._timestamp(1).tzinfo is UTC
    assert quota._timestamp("") is None
    assert quota._timestamp([1]) is None
    assert quota._timestamp("2026-09-05T20:50:00") == NOW
    plus_two = timezone(timedelta(hours=2))
    parsed = quota._timestamp("2026-09-05T22:50:00+02:00")
    assert parsed is not None
    assert parsed.utcoffset() == timedelta(hours=2)
    assert parsed == datetime(2026, 9, 5, 22, 50, tzinfo=plus_two)
    assert quota._timestamp("2026-09-05T20:50:00").tzinfo is UTC


def test_percent_accepts_zero_and_rejects_with_one_message() -> None:
    assert quota._percent(0) == 0.0
    assert quota._percent(0.5) == 0.5
    for bad in (True, "5", -0.5):
        with pytest.raises(ValueError, match=r"^invalid quota percentage$"):
            quota._percent(bad)


def test_newer_snapshot_keeps_the_first_on_a_tie() -> None:
    first = QuotaSnapshot("codex", Availability.AVAILABLE, "a", observed_at=NOW)
    second = QuotaSnapshot("codex", Availability.EXHAUSTED, "b", observed_at=NOW)
    assert quota._newer_snapshot(first, second) is first


# -- Codex process tree -----------------------------------------------------


def test_environment_exactly_at_the_bound_is_read_in_full(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(quota, "PROC", tmp_path)
    (tmp_path / "5").mkdir()
    value = b"CODEX_HOME=/h/xz"
    padding = b"A=" + b"y" * (quota._PROCESS_ENVIRONMENT_BYTES - len(value) - 3) + b"\0"
    raw = padding + value
    assert len(raw) == quota._PROCESS_ENVIRONMENT_BYTES
    (tmp_path / "5" / "environ").write_bytes(raw)
    assert quota._process_codex_home(5) == Path("/h/xz")
    (tmp_path / "5" / "environ").write_bytes(raw + b"\0")
    assert quota._process_codex_home(5) is None


def test_environment_value_with_invalid_utf8_is_replaced(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(quota, "PROC", tmp_path)
    (tmp_path / "5").mkdir()
    (tmp_path / "5" / "environ").write_bytes(b"CODEX_HOME=/h/\xff\0")
    assert quota._process_codex_home(5) == Path("/h/�")


def test_worker_children_follow_numeric_thread_order(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(quota, "PROC", tmp_path)
    task = tmp_path / "1" / "task"
    for thread, children in (("1", "1"), ("9", "90"), ("10", "100")):
        (task / thread).mkdir(parents=True)
        (task / thread / "children").write_text(children)
    assert quota._process_children(1) == (1, 90, 100)


def test_child_list_exactly_at_the_bound_is_used(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(quota, "PROC", tmp_path)
    task = tmp_path / "1" / "task"
    (task / "1").mkdir(parents=True)
    (task / "2").mkdir(parents=True)
    limit = quota._PROCESS_CHILD_LIST_BYTES
    (task / "1" / "children").write_text(" " * (limit - 2) + "7 ")
    (task / "2" / "children").write_text("8")
    assert quota._process_children(1) == (7, 8)
    (task / "1" / "children").write_text(" " * (limit - 1) + "7 ")
    assert quota._process_children(1) == (8,)


def _attach(proc: Path, pid: int, targets: tuple[Path, ...], *, home: Path | None = None) -> None:
    process = proc / str(pid)
    (process / "task" / str(pid)).mkdir(parents=True)
    (process / "task" / str(pid) / "children").write_text("")
    (process / "environ").write_bytes(f"CODEX_HOME={home}\0".encode() if home else b"")
    (process / "fd").mkdir()
    for number, target in enumerate(targets, start=10):
        (process / "fd" / str(number)).symlink_to(target)


def test_default_home_is_dot_codex_below_the_user_home(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    rollout = tmp_path / ".codex" / "sessions" / "rollout-a.jsonl"
    rollout.parent.mkdir(parents=True)
    rollout.write_bytes(_line(_event()))
    proc = tmp_path / "proc"
    _attach(proc, 4, (rollout,))
    monkeypatch.setattr(quota, "PROC", proc)
    assert quota._find_codex_rollouts(4) == (rollout,)


def test_rollout_names_need_sessions_jsonl_and_rollout_prefix(tmp_path, monkeypatch) -> None:
    home = tmp_path / "home"
    sessions = home / "sessions"
    sessions.mkdir(parents=True)
    wrong_suffix = sessions / "rollout-a.txt"
    no_prefix = sessions / "other.jsonl"
    good = sessions / "rollout-b.jsonl"
    for path in (wrong_suffix, no_prefix, good):
        path.write_text("")
    proc = tmp_path / "proc"
    _attach(proc, 4, (wrong_suffix, no_prefix, good), home=home)
    monkeypatch.setattr(quota, "PROC", proc)
    assert quota._find_codex_rollouts(4) == (good,)


def test_child_of_another_profile_cannot_contribute_a_selected_home_rollout(
    tmp_path, monkeypatch
) -> None:
    home = tmp_path / "home"
    rollout = home / "sessions" / "rollout-a.jsonl"
    rollout.parent.mkdir(parents=True)
    rollout.write_text("")
    proc = tmp_path / "proc"
    _attach(proc, 4, (), home=home)
    (proc / "4" / "task" / "4" / "children").write_text("5")
    _attach(proc, 5, (rollout,), home=tmp_path / "other")
    monkeypatch.setattr(quota, "PROC", proc)
    assert quota._find_codex_rollouts(4) == ()


def _fixed_candidates(monkeypatch, *paths: Path) -> None:
    monkeypatch.setattr(quota, "_find_codex_rollouts", lambda pid: paths)


def test_equal_event_times_prefer_the_larger_path(tmp_path, monkeypatch) -> None:
    first = tmp_path / "a.jsonl"
    second = tmp_path / "b.jsonl"
    for path in (first, second):
        path.write_bytes(_line(_event()))
    _fixed_candidates(monkeypatch, first, second)
    assert quota.find_codex_rollout(1) == second


def test_newer_event_wins_even_on_a_smaller_path(tmp_path, monkeypatch) -> None:
    newer = tmp_path / "a.jsonl"
    older = tmp_path / "b.jsonl"
    newer.write_bytes(_line(_event("2026-09-05T20:50:00Z")))
    older.write_bytes(_line(_event("2026-09-05T20:00:00Z")))
    _fixed_candidates(monkeypatch, newer, older)
    assert quota.find_codex_rollout(1) == newer


def test_event_at_the_clock_skew_limit_still_counts(tmp_path, monkeypatch) -> None:
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW

    monkeypatch.setattr(quota, "datetime", Clock)
    at_limit = tmp_path / "a.jsonl"
    current = tmp_path / "b.jsonl"
    at_limit.write_bytes(_line(_event("2026-09-05T20:55:00Z")))
    current.write_bytes(_line(_event("2026-09-05T20:40:00Z")))
    _fixed_candidates(monkeypatch, at_limit, current)
    assert quota.find_codex_rollout(1) == at_limit


def test_mtime_fallback_prefers_newer_file_then_larger_path(tmp_path, monkeypatch) -> None:
    newer = tmp_path / "a.jsonl"
    older = tmp_path / "b.jsonl"
    for path in (newer, older):
        path.write_text("{}\n")
    os.utime(newer, ns=(2_000_000_000, 2_000_000_000))
    os.utime(older, ns=(1_000_000_000, 1_000_000_000))
    _fixed_candidates(monkeypatch, newer, older)
    assert quota.find_codex_rollout(1) == newer
    os.utime(newer, ns=(1_000_000_000, 1_000_000_000))
    _fixed_candidates(monkeypatch, newer, older)
    assert quota.find_codex_rollout(1) == older


# -- Codex rollout parsing --------------------------------------------------


def test_invalid_utf8_inside_a_string_is_replaced_not_skipped() -> None:
    raw = json.dumps(_event(plan_type="PLAN")).encode().replace(b"PLAN", b"\xff")
    found = quota._parse_rate_limits(raw)
    assert found[0][0]["plan_type"] == "�"


def test_malformed_newer_lines_do_not_hide_older_usable_state() -> None:
    older = _line(_event("2026-09-05T20:00:00Z"))
    broken_json = b'{"rate_limits": \n'
    no_payload = json.dumps({"payload": [], "note": "rate_limits"}).encode() + b"\n"
    found = quota._parse_rate_limits(older + broken_json + no_payload)
    assert [at for _, at in found] == [datetime(2026, 9, 5, 20, tzinfo=UTC)]


def test_codex_windows_scope_resets_and_skipped_entries() -> None:
    windows = quota._codex_windows(
        {
            "primary": "not-an-object",
            "secondary": {"used_percent": 5, "resets_at": 1788776333},
        }
    )
    assert windows == [
        QuotaWindow("weekly", 5.0, datetime.fromtimestamp(1788776333, tz=UTC)),
    ]
    # What was skipped is still reported, so the rest cannot mean available.
    assert quota._codex_unreadable({"primary": "not-an-object"}) is True
    windows = quota._codex_windows(
        {
            "primary": {"used_percent": None},
            "secondary": {"used_percent": 1, "window_minutes": 300},
        }
    )
    assert windows == [QuotaWindow("session", 1.0, None)]
    assert quota._codex_unreadable({"primary": {"used_percent": None}}) is True
    assert quota._codex_unreadable({"primary": None, "secondary": {"used_percent": 1}}) is False
    windows = quota._codex_windows({"primary": {"used_percent": 3, "window_minutes": 10080}})
    assert windows == [QuotaWindow("weekly", 3.0, None)]


def _codex_snapshot(tmp_path: Path, monkeypatch, event: dict) -> QuotaSnapshot:
    rollout = tmp_path / "rollout.jsonl"
    rollout.write_bytes(_line(event))
    monkeypatch.setattr(quota, "find_codex_rollout", lambda pid: rollout)
    return CodexRolloutSource().snapshot(pid=1)


def test_codex_snapshot_fields_and_reached_note(tmp_path, monkeypatch) -> None:
    snapshot = _codex_snapshot(tmp_path, monkeypatch, _event())
    assert (snapshot.provider, snapshot.source, snapshot.note) == ("codex", "codex-rollout", "")
    assert snapshot.observed_at == NOW
    reached = _codex_snapshot(tmp_path, monkeypatch, _event(rate_limit_reached_type="weekly"))
    assert reached.availability is Availability.EXHAUSTED
    assert reached.note == "weekly"


def test_codex_fail_closed_notes(tmp_path, monkeypatch) -> None:
    source = CodexRolloutSource()
    assert source.snapshot() == QuotaSnapshot(
        "codex", Availability.UNKNOWN, "codex-rollout", note="no-pid"
    )
    monkeypatch.setattr(quota, "find_codex_rollout", lambda pid: None)
    assert source.snapshot(pid=1) == QuotaSnapshot(
        "codex", Availability.UNKNOWN, "codex-rollout", note="no-rollout-file"
    )
    empty = tmp_path / "empty.jsonl"
    empty.write_text("")
    monkeypatch.setattr(quota, "find_codex_rollout", lambda pid: empty)
    assert source.snapshot(pid=1) == QuotaSnapshot(
        "codex", Availability.UNKNOWN, "codex-rollout", note="no-rate-limit-event"
    )

    def explode(pid: int) -> Path:
        raise RuntimeError

    monkeypatch.setattr(quota, "find_codex_rollout", explode)
    assert source.snapshot(pid=1) == QuotaSnapshot(
        "codex", Availability.UNKNOWN, "codex-rollout", note="error:RuntimeError"
    )


def _account_rollout(tmp_path: Path, *, account: bool) -> Path:
    home = tmp_path / "home"
    rollout = home / "sessions" / "rollout-a.jsonl"
    rollout.parent.mkdir(parents=True)
    if account:
        auth = home / "auth.json"
        auth.write_text(json.dumps({"tokens": {"account_id": "acct"}}))
        auth.chmod(0o600)
    return rollout


@pytest.mark.parametrize(("account", "limit_id"), [(True, 5), (True, ""), (False, "codex")])
def test_only_a_known_account_and_named_limit_share_quota(
    tmp_path, monkeypatch, account, limit_id
) -> None:
    rollout = _account_rollout(tmp_path, account=account)
    monkeypatch.setattr(quota, "find_codex_rollout", lambda pid: rollout)
    # Far ahead of the login files, which must be older than their process.
    monkeypatch.setattr(quota, "read_start_time", lambda pid: 10**12 + pid)
    source = CodexRolloutSource()
    rollout.write_bytes(_line(_event("2026-09-05T20:50:00Z", limit_id=limit_id)))
    assert source.snapshot(pid=1).observed_at == NOW
    rollout.write_bytes(_line(_event("2026-09-05T20:00:00Z", limit_id=limit_id, x=1)))
    assert source.snapshot(pid=1).observed_at == datetime(2026, 9, 5, 20, tzinfo=UTC)


# -- Claude documents -------------------------------------------------------


def test_claude_document_ignores_non_integer_process_fields() -> None:
    document = quota._claude_document(
        {"source": "claude", "process": {"pid": "7", "start_time": 9.0}}, "claude", "s"
    )
    assert document is not None
    assert (document.pid, document.start_time) == (None, None)
    broken = quota._claude_document(
        {"source": "claude", "process": {"pid": "7", "start_time": "9"}, "updated_at": 1e20},
        "claude",
        "s",
    )
    assert broken is not None
    assert (broken.pid, broken.start_time) == (None, None)
    assert broken.invalid_timestamp is True
    assert broken.snapshot == QuotaSnapshot(
        "claude", Availability.UNKNOWN, "s", note="error:OverflowError"
    )


def test_claude_document_windows_fields_and_errors() -> None:
    document = quota._claude_document(
        {
            "source": "claude",
            "updated_at": 1,
            "five_hour": "x",
            "seven_day": {"used_percentage": 10, "resets_at": 1788674400},
        },
        "claude",
        "s",
    )
    assert document is not None
    assert document.invalid_timestamp is False
    assert document.snapshot == QuotaSnapshot(
        "claude",
        Availability.UNKNOWN,
        "s",
        observed_at=datetime(1970, 1, 1, 0, 0, 1, tzinfo=UTC),
        windows=(QuotaWindow("weekly", 10.0, datetime.fromtimestamp(1788674400, tz=UTC)),),
        note="unreadable-window",
    )
    failed = quota._claude_document(
        {"source": "claude", "updated_at": 1, "five_hour": {"used_percentage": -1}},
        "claude",
        "s",
    )
    assert failed is not None
    assert failed.snapshot == QuotaSnapshot(
        "claude",
        Availability.UNKNOWN,
        "s",
        observed_at=datetime(1970, 1, 1, 0, 0, 1, tzinfo=UTC),
        note="error:ValueError",
    )


def test_a_non_object_legacy_file_is_simply_absent(tmp_path) -> None:
    path = tmp_path / "claude.json"
    path.write_text("[1]")
    assert ClaudeStatuslineSource(path).snapshot() == QuotaSnapshot(
        "claude", Availability.UNKNOWN, "claude-statusline", note="no-statusline-file"
    )


def _claude(**fields: object) -> str:
    return json.dumps({"source": "claude", "five_hour": {"used_percentage": 1}, **fields})


def test_invalid_timestamp_blocks_even_beside_valid_files(tmp_path) -> None:
    (tmp_path / "claude-a.json").write_text(_claude(updated_at=1e20))
    (tmp_path / "claude.json").write_text(_claude(updated_at=1788641342))
    snapshot = ClaudeStatuslineSource(tmp_path / "claude.json").snapshot()
    assert snapshot == QuotaSnapshot(
        "claude", Availability.UNKNOWN, "claude-statusline", note="error:OverflowError"
    )


def test_newest_document_wins_and_ties_keep_the_first(tmp_path) -> None:
    source = ClaudeStatuslineSource(tmp_path / "claude.json")
    (tmp_path / "claude-a.json").write_text(_claude(updated_at=1000))
    (tmp_path / "claude.json").write_text(_claude(updated_at=2000, seven_day={}))
    assert source.snapshot().observed_at == datetime.fromtimestamp(2000, tz=UTC)
    (tmp_path / "claude.json").write_text(
        _claude(updated_at=1000, five_hour={"used_percentage": 100})
    )
    assert source.snapshot().availability is Availability.AVAILABLE
    (tmp_path / "claude-a.json").write_text(_claude())
    (tmp_path / "claude.json").write_text(_claude(five_hour={"used_percentage": 100}))
    assert source.snapshot().availability is Availability.AVAILABLE


def test_document_exactly_at_the_size_bound_is_read(tmp_path) -> None:
    body = _claude(updated_at=1788641342).encode()
    path = tmp_path / "claude.json"
    path.write_bytes(b" " * (quota._CLAUDE_FILE_BYTES - len(body)) + body)
    snapshot = ClaudeStatuslineSource(path).snapshot()
    assert snapshot.availability is Availability.AVAILABLE
    assert (snapshot.provider, snapshot.source) == ("claude", "claude-statusline")


def test_unstatable_candidate_is_skipped_without_losing_others(tmp_path) -> None:
    for index in range(20):
        (tmp_path / f"claude-gone{index}.json").symlink_to(tmp_path / f"missing{index}")
    (tmp_path / "claude-good.json").write_text(_claude(updated_at=1788641342))
    snapshot = ClaudeStatuslineSource(tmp_path / "claude.json").snapshot()
    assert snapshot.availability is Availability.AVAILABLE


def test_claude_fail_closed_notes_name_provider_and_source(tmp_path, monkeypatch) -> None:
    def expect(snapshot: QuotaSnapshot, note: str) -> None:
        assert snapshot == QuotaSnapshot(
            "claude", Availability.UNKNOWN, "claude-statusline", note=note
        )

    missing = ClaudeStatuslineSource(tmp_path / "absent" / "claude.json")
    expect(missing.snapshot(), "no-statusline-file")
    source = ClaudeStatuslineSource(tmp_path / "claude.json")
    expect(source.snapshot(), "no-statusline-file")
    (tmp_path / "claude-x.json").write_text(json.dumps({"source": "codex"}))
    expect(source.snapshot(), "no-statusline-file")
    monkeypatch.setattr(quota, "read_start_time", lambda pid: 1)
    expect(source.snapshot(pid=2), "no-process-bound-statusline-file")

    starts = iter([1, 2])
    monkeypatch.setattr(quota, "read_start_time", lambda pid: next(starts))
    expect(source.snapshot(pid=2), "process-changed")

    def gone(pid: int) -> int:
        raise quota.ProcessGoneError(str(pid))

    monkeypatch.setattr(quota, "read_start_time", gone)
    expect(source.snapshot(pid=2), "process-gone")

    def broken(pid: int) -> int:
        raise RuntimeError

    monkeypatch.setattr(quota, "read_start_time", broken)
    expect(source.snapshot(pid=2), "error:RuntimeError")


def test_changes_during_a_scan_name_provider_and_source(tmp_path, monkeypatch) -> None:
    path = tmp_path / "claude-a.json"
    path.write_text(_claude(updated_at=1))
    source = ClaudeStatuslineSource(tmp_path / "claude.json")
    real = quota._file_version
    calls = {"n": 0}

    def drifting(target: Path):
        version = real(target)
        if target == path:
            calls["n"] += 1
            if calls["n"] == 4:
                return (*version[:4], version[4] + 1)
        return version

    monkeypatch.setattr(quota, "_file_version", drifting)
    assert source.snapshot() == QuotaSnapshot(
        "claude", Availability.UNKNOWN, "claude-statusline", note="statusline-changed"
    )

    seen = {"n": 0}

    def directory_drift(target: Path):
        version = real(target)
        if target == tmp_path:
            seen["n"] += 1
            if seen["n"] == 2:
                return (*version[:4], version[4] + 1)
        return version

    monkeypatch.setattr(quota, "_file_version", directory_drift)
    assert source.snapshot() == QuotaSnapshot(
        "claude", Availability.UNKNOWN, "claude-statusline", note="statusline-directory-changed"
    )


# -- Claude bridge-file pruning ---------------------------------------------


def _gone(monkeypatch) -> None:
    def start_time(pid: int) -> int:
        raise quota.ProcessGoneError(str(pid))

    monkeypatch.setattr(quota, "read_start_time", start_time)


def _bridge(path: Path, process: dict, *, mtime_ns: int = 10**18) -> None:
    path.write_text(_claude(process=process))
    os.utime(path, ns=(mtime_ns, mtime_ns))


def test_prune_uses_the_given_clock_and_its_exact_day_boundary(tmp_path, monkeypatch) -> None:
    _gone(monkeypatch)
    path = tmp_path / "claude-a.json"
    _bridge(path, {"pid": 3, "start_time": 4})
    source = ClaudeStatuslineSource(tmp_path / "claude.json")
    assert source.prune_stale(now=1e9 + DAY - 0.5) == 0
    assert source.prune_stale(now=1e9 + DAY) == 1
    assert not path.exists()
    assert path not in source._parsed


def test_prune_needs_the_bridge_name_and_both_process_fields(tmp_path, monkeypatch) -> None:
    _gone(monkeypatch)
    _bridge(tmp_path / "claude-a.txt", {"pid": 3, "start_time": 4})
    _bridge(tmp_path / "other.json", {"pid": 3, "start_time": 4})
    _bridge(tmp_path / "claude-nostart.json", {"pid": 3})
    source = ClaudeStatuslineSource(tmp_path / "claude.json")
    assert source.prune_stale(now=1e9 + 2 * DAY) == 0
    assert len(list(tmp_path.iterdir())) == 3


def test_prune_continues_past_unstatable_entries(tmp_path, monkeypatch) -> None:
    _gone(monkeypatch)
    for index in range(20):
        (tmp_path / f"claude-gone{index}.json").symlink_to(tmp_path / f"missing{index}")
    _bridge(tmp_path / "claude-old.json", {"pid": 3, "start_time": 4})
    source = ClaudeStatuslineSource(tmp_path / "claude.json")
    assert source.prune_stale(now=1e9 + 2 * DAY) == 1


def test_prune_runs_again_exactly_at_the_interval(tmp_path, monkeypatch) -> None:
    source = ClaudeStatuslineSource(tmp_path / "claude.json")
    calls = []
    monkeypatch.setattr(source, "prune_stale", lambda: calls.append(1) or 0)
    clock = iter([1000.0, 1000.0 + quota._CLAUDE_PRUNE_INTERVAL_SECONDS])
    monkeypatch.setattr(quota.time, "monotonic", lambda: next(clock))
    source.snapshot()
    source.snapshot()
    assert len(calls) == 2


def test_default_sources_paths_and_daemon_fallback(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "xdg"))
    sources = quota.default_sources()
    codex = sources["codex"]
    claude = sources["claude"]
    assert isinstance(codex, CodexRolloutSource)
    assert isinstance(codex.fallback, CodexDaemonSource)
    assert isinstance(claude, ClaudeStatuslineSource)
    assert claude.path == tmp_path / "xdg/agent-while-true/quota/claude.json"
