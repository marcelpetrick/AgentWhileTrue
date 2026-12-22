# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pin the exact `summary` report text, its counting, window bounds and log-file parsing."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from agent_while_true.logging_setup import LOG_BACKUPS
from agent_while_true.summary import MAX_LINE_BYTES, _duration, render_summary
from agent_while_true.whip import WhipTotals

NOW = datetime(2026, 11, 25, 12, 34, 56, 789000, tzinfo=UTC)


def _stamp(at: datetime) -> str:
    return at.astimezone().strftime("%Y-%m-%d %H:%M:%S,%f")[:-3]


def _line(at: datetime, body: str) -> str:
    return f"{_stamp(at)} INFO {body}\n"


def _at(minutes_ago: float) -> datetime:
    return NOW - timedelta(minutes=minutes_ago)


def _interval(start: datetime, end: datetime, blocked: str = "true", extra: str = "") -> str:
    return (
        f"event=supervision_interval start={start.isoformat()} end={end.isoformat()} "
        f"blocked={blocked}{extra}"
    )


def _log(tmp_path: Path, *lines: str) -> Path:
    path = tmp_path / "agent-while-true.log"
    path.write_text("".join(lines), encoding="utf-8")
    return path


def _counts_line(text: str) -> str:
    return text.splitlines()[1]


def test_complete_report_counts_every_category_exactly(tmp_path: Path) -> None:
    events = [
        "event=resume_sent provider=claude",
        "event=resume_sent provider=codex",
        "event=resume_verified result=resumed",
        "event=resume_verified result=resumed",
        "event=resume_verified result=armed-provider-wait",
        "event=resume_verified result=armed-provider-wait",
        "event=resume_verified result=capacity-recovered",
        "event=resume_verified result=capacity-recovered",
        "event=resume_send_failed",
        "event=resume_not_verified",
        "event=resume_verification_failed",
        "event=resume_cancelled_on_revalidation",
        "event=resume_cancelled_prompt_changed",
        "event=resume_declined_by_user",
        "event=resume_refused",
        "event=resume_retry_scheduled",
        "event=resume_retry_scheduled",
        "event=resume_gave_up",
        "event=resume_gave_up",
        "event=approval_sent session=a",
        "event=approval_sent session=b",
        "event=approval_sent session=a reason=resent",
        "event=approval_sent session=b reason=resent",
        "event=approval_refused",
        "event=approval_refused",
        "event=whip_cracked",
        "event=whip_cracked",
        "event=whip_delivered",
        "event=whip_delivered",
        _interval(_at(10), _at(9)),
        _interval(_at(8), _at(5), blocked="false"),
    ]
    path = _log(
        tmp_path, *(_line(_at(30 - index * 0.5), body) for index, body in enumerate(events))
    )
    totals = tmp_path / "whip-totals.json"
    WhipTotals.load(totals).add(cracks=7, delivered=3)

    text = render_summary(path, now=NOW, days=1, whip_totals=totals)

    assert text == "\n".join(
        [
            "Operational summary (last 24 hours)",
            "Last 24 hours: sent=2 verified=2 provider-wait=2 capacity-recovered=2 "
            "failures=3 refusals=4",
            "Retry episodes: scheduled=2 gave-up=2",
            "Auto-yes: approved=2 resent=2 refused=2 sessions=2",
            "Whip: cracks=2 reminders=2",
            "Whip all time: cracks=7 reminders=3",
            "Measured blocked session-time: 1m (partial coverage)",
            "Measured observed session-time: 4m (partial coverage)",
            "Event counts use retained logs; refusal counts may be incomplete.",
        ]
    )


def test_report_without_evidence_names_the_window_and_unavailable_time(tmp_path: Path) -> None:
    text = render_summary(tmp_path / "missing.log", now=NOW, days=7)
    assert text == "\n".join(
        [
            "Operational summary (last 7 days)",
            "Last 7 days: sent=0 verified=0 provider-wait=0 capacity-recovered=0 "
            "failures=0 refusals=0",
            "Retry episodes: scheduled=0 gave-up=0",
            "Auto-yes: approved=0 resent=0 refused=0 sessions=0",
            "Whip: cracks=0 reminders=0",
            "Measured blocked session-time: unavailable (no interval evidence)",
            "Measured observed session-time: unavailable (no interval evidence)",
            "Event counts use retained logs; refusal counts may be incomplete.",
        ]
    )


def test_window_includes_both_exact_bounds_to_the_millisecond(tmp_path: Path) -> None:
    start = NOW - timedelta(days=1)
    path = _log(
        tmp_path,
        _line(start, "event=resume_sent"),
        _line(start - timedelta(milliseconds=1), "event=resume_sent"),
        _line(NOW, "event=resume_sent"),
        _line(NOW + timedelta(milliseconds=1), "event=resume_sent"),
    )
    assert _counts_line(render_summary(path, now=NOW, days=1)).startswith("Last 24 hours: sent=2 ")


def test_out_of_window_or_unparsable_lines_do_not_stop_the_scan(tmp_path: Path) -> None:
    path = _log(
        tmp_path,
        "garbage without a timestamp\n",
        _line(NOW + timedelta(hours=1), "event=resume_sent"),
        _line(_at(1), "event=resume_sent"),
    )
    assert "sent=1 " in render_summary(path, now=NOW, days=1)


def test_every_rotated_backup_is_read_and_nothing_else(tmp_path: Path) -> None:
    path = tmp_path / "agent-while-true.log"
    # No live log and a gap in the rotation: later backups still count.
    for number in (0, 2, LOG_BACKUPS, LOG_BACKUPS + 1):
        path.with_name(f"{path.name}.{number}").write_text(
            _line(_at(number + 1), "event=resume_sent"), encoding="utf-8"
        )
    path.with_name(f"{path.name}.1").mkdir()
    assert "sent=2 " in render_summary(path, now=NOW, days=1)


def test_a_line_of_exactly_the_maximum_size_is_still_read(tmp_path: Path) -> None:
    prefix = _line(_at(1), "event=resume_sent pad=").rstrip("\n")
    exact = prefix + "x" * (MAX_LINE_BYTES - len(prefix) - 1) + "\n"
    assert len(exact.encode()) == MAX_LINE_BYTES
    path = _log(tmp_path, exact)
    assert "sent=1 " in render_summary(path, now=NOW, days=1)


def test_an_oversized_line_is_drained_up_to_its_real_end(tmp_path: Path) -> None:
    # The bytes after the first oversized read look like a whole event line,
    # but they belong to the oversized line and must be skipped with it.
    hidden = _line(_at(2), "event=resume_sent")
    path = _log(tmp_path, "x" * (MAX_LINE_BYTES + 1) + hidden, _line(_at(1), "event=whip_cracked"))
    text = render_summary(path, now=NOW, days=1)
    assert "sent=0 " in text
    assert "Whip: cracks=1 " in text


def test_a_carriage_return_at_a_read_boundary_ends_an_oversized_line(tmp_path: Path) -> None:
    path = tmp_path / "agent-while-true.log"
    tail = _line(_at(1), "event=resume_sent")
    path.write_bytes(
        b"x" * (MAX_LINE_BYTES + 1) + b"y" * MAX_LINE_BYTES + b"\r" + tail.encode("utf-8")
    )
    assert "sent=1 " in render_summary(path, now=NOW, days=1)


def test_a_hash_is_data_not_a_comment(tmp_path: Path) -> None:
    body = _interval(_at(2), _at(1)).replace("event=supervision_interval ", "")
    path = _log(tmp_path, _line(_at(1), f"event=supervision_interval #x {body}"))
    assert "Measured blocked session-time: 1m (partial coverage)" in render_summary(
        path, now=NOW, days=1
    )


def test_a_bare_word_never_overrides_a_field(tmp_path: Path) -> None:
    path = _log(tmp_path, _line(_at(1), _interval(_at(2), _at(1)) + " blocked"))
    assert "Measured blocked session-time: 1m (partial coverage)" in render_summary(
        path, now=NOW, days=1
    )


def test_field_values_keep_everything_after_the_first_equals_sign(tmp_path: Path) -> None:
    path = _log(
        tmp_path,
        _line(_at(2), "event=approval_sent session=tab=1"),
        _line(_at(1), "event=approval_sent session=tab=2"),
    )
    assert "Auto-yes: approved=2 resent=0 refused=0 sessions=2" in render_summary(
        path, now=NOW, days=1
    )


@pytest.mark.parametrize(
    ("start", "end", "blocked", "observed"),
    [
        # Exactly the longest accepted interval.
        (_at(3), _at(0), "3m", "3m"),
        # An hour and a quarter of evidence reads in hours and minutes.
        (None, None, "1h 15m", "1h 15m"),
    ],
)
def test_interval_lengths_add_up(
    tmp_path: Path, start: datetime | None, end: datetime | None, blocked: str, observed: str
) -> None:
    if start is not None and end is not None:
        lines = [_line(_at(0), _interval(start, end))]
    else:
        lines = [
            _line(_at(0), _interval(_at(minute + 3), _at(minute))) for minute in range(0, 75, 3)
        ]
    text = render_summary(_log(tmp_path, *lines), now=NOW, days=1)
    assert f"Measured blocked session-time: {blocked} (partial coverage)" in text
    assert f"Measured observed session-time: {observed} (partial coverage)" in text


def test_an_interval_ending_exactly_at_the_window_start_adds_nothing(tmp_path: Path) -> None:
    window_start = NOW - timedelta(days=1)
    path = _log(
        tmp_path,
        _line(_at(1), _interval(window_start - timedelta(minutes=1), window_start)),
        _line(_at(1), _interval(_at(2), _at(2))),
        _line(_at(1), _interval(_at(4), _at(1) + timedelta(milliseconds=1))),
    )
    assert "unavailable (no interval evidence)" in render_summary(path, now=NOW, days=1)


def test_an_unblocked_interval_counts_as_observed_only(tmp_path: Path) -> None:
    path = _log(tmp_path, _line(_at(1), _interval(_at(2), _at(1), blocked="false")))
    text = render_summary(path, now=NOW, days=1)
    assert "Measured blocked session-time: 0s (partial coverage)" in text
    assert "Measured observed session-time: 1m (partial coverage)" in text


def test_an_interval_ending_now_counts(tmp_path: Path) -> None:
    path = _log(tmp_path, _line(_at(0), _interval(_at(1), NOW)))
    assert "Measured observed session-time: 1m (partial coverage)" in render_summary(
        path, now=NOW, days=1
    )


def test_an_hour_reads_as_an_hour() -> None:
    assert _duration(3600) == "1h"
    assert _duration(3599) == "59m 59s"
    assert _duration(60) == "1m"
