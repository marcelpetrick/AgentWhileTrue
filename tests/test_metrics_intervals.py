# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pin the exact supervision intervals the observation metrics log, and their boundaries."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from agent_while_true.fsm import SupervisedSession
from agent_while_true.metrics import ObservationMetrics
from agent_while_true.proc import ProcessIdentity
from agent_while_true.terminal.base import SessionRef

NOW = datetime(2026, 9, 10, tzinfo=UTC)


class RecordingLog:
    def __init__(self) -> None:
        self.rows: list[tuple[str, dict[str, object]]] = []

    def info(self, event: str, **fields: object) -> None:
        self.rows.append((event, fields))


def _session(state: str = "LIMIT_BLOCKED", pid: int = 123) -> SupervisedSession:
    return SupervisedSession(
        SessionRef("konsole", "org.kde.konsole-1", f"/Sessions/{pid}"),
        ProcessIdentity(pid, 1, "pts/1", "/bin/claude"),
        "claude",
        observed_state=state,
        observed_at=NOW,
    )


def _at(seconds: float) -> datetime:
    return NOW + timedelta(seconds=seconds)


def _spans(log: RecordingLog) -> list[tuple[str, float, float, object]]:
    return [
        (
            event,
            (fields["start"] - NOW).total_seconds(),  # type: ignore[operator]
            (fields["end"] - NOW).total_seconds(),  # type: ignore[operator]
            fields["blocked"],
        )
        for event, fields in log.rows
    ]


def _feed(
    metrics: ObservationMetrics,
    session: SupervisedSession,
    points: list[tuple[float, float]],
    max_gap: float = 4,
) -> None:
    for seconds, monotonic in points:
        session.observed_at = _at(seconds)
        metrics.record([session], monotonic=monotonic, max_gap=max_gap)


def test_a_blocked_interval_is_logged_with_its_exact_fields() -> None:
    log = RecordingLog()
    metrics = ObservationMetrics(log)
    session = _session()
    _feed(metrics, session, [(0, 0), (2, 2)])
    metrics.reset()
    assert log.rows == [("supervision_interval", {"start": _at(0), "end": _at(2), "blocked": True})]
    assert metrics.samples == {}


def test_every_blocked_state_counts_as_blocked_and_active_states_do_not() -> None:
    for state, blocked in [
        ("LIMIT_BLOCKED", True),
        ("WAITING_FOR_RESET", True),
        ("RESET_GRACE_PERIOD", True),
        ("READY_TO_RESUME", True),
        ("ACTIVE", False),
        ("LIMIT_WARNING", False),
    ]:
        log = RecordingLog()
        metrics = ObservationMetrics(log)
        _feed(metrics, _session(state), [(0, 0), (2, 2)])
        metrics.reset()
        assert _spans(log) == [("supervision_interval", 0, 2, blocked)], state


def test_a_gap_of_exactly_max_gap_is_still_contiguous() -> None:
    log = RecordingLog()
    metrics = ObservationMetrics(log)
    _feed(metrics, _session(), [(0, 0), (4, 4), (8.5, 8.5)])
    metrics.reset()
    # 0-4 is contiguous; 4 -> 8.5 exceeds the gap and starts a new sample.
    assert _spans(log) == [("supervision_interval", 0, 4, True)]


def test_wall_and_monotonic_clocks_may_differ_by_exactly_one_second() -> None:
    log = RecordingLog()
    metrics = ObservationMetrics(log)
    _feed(metrics, _session(), [(0, 10), (3, 12), (5, 15.5)])
    metrics.reset()
    assert _spans(log) == [("supervision_interval", 0, 3, True)]


def test_a_monotonic_clock_that_did_not_advance_is_not_elapsed_time() -> None:
    log = RecordingLog()
    metrics = ObservationMetrics(log)
    _feed(metrics, _session(), [(0, 5), (1, 5), (2, 6)])
    metrics.reset()
    assert _spans(log) == [("supervision_interval", 1, 2, True)]


def test_a_change_between_blocked_and_active_splits_the_interval() -> None:
    log = RecordingLog()
    metrics = ObservationMetrics(log)
    session = _session()
    _feed(metrics, session, [(0, 0), (2, 2)])
    session.observed_state = "ACTIVE"
    _feed(metrics, session, [(4, 4), (6, 6)])
    metrics.reset()
    assert _spans(log) == [
        ("supervision_interval", 0, 2, True),
        ("supervision_interval", 4, 6, False),
    ]


def test_a_sample_flushes_once_a_full_minute_has_accumulated() -> None:
    log = RecordingLog()
    metrics = ObservationMetrics(log)
    _feed(metrics, _session(), [(second, second) for second in range(0, 62, 2)])
    assert _spans(log) == [("supervision_interval", 0, 60, True)]
    metrics.reset()
    # The flush moved the start to the last observation: nothing is left over.
    assert len(log.rows) == 1


def test_an_observation_exactly_at_the_decision_time_is_measured() -> None:
    log = RecordingLog()
    metrics = ObservationMetrics(log)
    session = _session()
    session.decision_at = _at(2)
    _feed(metrics, session, [(2, 2), (4, 4)])
    metrics.reset()
    assert _spans(log) == [("supervision_interval", 2, 4, True)]


def test_an_observation_older_than_the_decision_ends_the_sample() -> None:
    log = RecordingLog()
    metrics = ObservationMetrics(log)
    session = _session()
    _feed(metrics, session, [(0, 0), (2, 2)])
    session.decision_at = _at(10)
    _feed(metrics, session, [(4, 4)])
    assert _spans(log) == [("supervision_interval", 0, 2, True)]
    assert metrics.samples == {}


def test_a_session_that_disappears_is_flushed_and_forgotten() -> None:
    log = RecordingLog()
    metrics = ObservationMetrics(log)
    first, second = _session(pid=1), _session(pid=2)
    for seconds in (0, 2):
        first.observed_at = second.observed_at = _at(seconds)
        metrics.record([first, second], monotonic=seconds, max_gap=4)
    metrics.record([second], monotonic=3, max_gap=4)
    assert _spans(log) == [("supervision_interval", 0, 2, True)]
    assert list(metrics.samples) == [(second.ref, second.identity)]


def test_an_unobserved_session_is_dropped_without_a_row() -> None:
    log = RecordingLog()
    metrics = ObservationMetrics(log)
    session = _session()
    _feed(metrics, session, [(0, 0)])
    session.observed_at = None
    metrics.record([session], monotonic=2, max_gap=4)
    assert log.rows == []
    assert metrics.samples == {}
