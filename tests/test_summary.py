# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

from datetime import UTC, datetime
from pathlib import Path

from agent_while_true.summary import render_summary

NOW = datetime(2026, 9, 10, 12, 0, tzinfo=UTC)


def _line(at: str, body: str) -> str:
    stamp = datetime.fromisoformat(at.replace("Z", "+00:00")).astimezone()
    return f"{stamp.strftime('%Y-%m-%d %H:%M:%S,%f')[:-3]} INFO {body}\n"


def test_summary_counts_safe_event_categories_and_provider_wait(tmp_path: Path) -> None:
    path = tmp_path / "agent-while-true.log"
    path.write_text(
        _line("2026-09-10T10:00:00+00:00", "event=resume_sent provider=claude session=/private")
        + _line(
            "2026-09-10T10:01:00+00:00",
            "event=resume_verified provider=claude result=resumed",
        )
        + _line(
            "2026-09-09T10:01:00+00:00",
            "event=resume_verified provider=claude result=armed-provider-wait",
        )
        + _line("2026-09-10T10:02:00+00:00", "event=resume_not_verified provider=claude")
        + _line("2026-09-10T10:03:00+00:00", "event=resume_refused provider=claude"),
    )
    text = render_summary(path, now=NOW, days=2)
    assert (
        "Last 2 days: sent=1 verified=1 provider-wait=1 capacity-recovered=0 failures=1 refusals=1"
        in text
    )
    assert "/private" not in text


def test_summary_reads_rotated_logs_and_ignores_future_or_malformed_lines(tmp_path: Path) -> None:
    path = tmp_path / "agent-while-true.log"
    path.write_text(_line("2026-09-10T11:00:00+00:00", "event=resume_sent provider=codex"))
    path.with_name("agent-while-true.log.1").write_text(
        _line("2026-09-10T09:00:00+00:00", "event=resume_send_failed provider=codex")
        + "not a structured line\n"
        + _line("2026-09-11T09:00:00+00:00", "event=resume_sent provider=codex")
    )
    text = render_summary(path, now=NOW, days=2)
    assert (
        "Last 2 days: sent=1 verified=0 provider-wait=0 capacity-recovered=0 failures=1 refusals=0"
        in text
    )


def test_summary_measures_clipped_session_time_and_marks_partial_coverage(tmp_path: Path) -> None:
    path = tmp_path / "agent-while-true.log"
    path.write_text(
        _line(
            "2026-09-10T11:59:00+00:00",
            "event=supervision_interval start=2026-09-10T11:59:00+00:00 "
            "end=2026-09-10T12:00:00+00:00 blocked=true",
        )
    )
    text = render_summary(path, now=NOW, days=1)
    assert "Measured blocked session-time: 1m (partial coverage)" in text
    assert "Measured observed session-time: 1m (partial coverage)" in text


def test_summary_without_interval_evidence_reports_unavailable(tmp_path: Path) -> None:
    path = tmp_path / "agent-while-true.log"
    path.write_text(_line("2026-09-10T11:00:00+00:00", "event=state_change reason=LIMIT_BLOCKED"))
    text = render_summary(path, now=NOW, days=1)
    assert "blocked session-time: unavailable" in text
    assert "observed session-time: unavailable" in text


def test_summary_skips_oversized_lines(tmp_path: Path) -> None:
    path = tmp_path / "agent-while-true.log"
    path.write_bytes(
        (b"2026-09-10 10:00:00,000 INFO event=resume_sent provider=bad " + b"x" * 20000 + b"\n")
        + _line("2026-09-10T10:01:00+00:00", "event=resume_sent provider=claude").encode()
    )
    text = render_summary(path, now=NOW, days=1)
    assert "Last 24 hours: sent=1" in text


def test_one_day_window_is_rolling_and_unknown_verification_is_not_counted(tmp_path: Path) -> None:
    path = tmp_path / "agent-while-true.log"
    path.write_text(
        _line("2026-09-09T12:00:01+00:00", "event=resume_sent provider=claude")
        + _line("2026-09-09T11:59:59+00:00", "event=resume_sent provider=claude")
        + _line("2026-09-10T11:00:00+00:00", "event=resume_verified result=other")
    )
    text = render_summary(path, now=NOW, days=1)
    assert "Last 24 hours: sent=1 verified=0" in text


def test_invalid_interval_fields_and_long_interval_are_ignored(tmp_path: Path) -> None:
    path = tmp_path / "agent-while-true.log"
    path.write_text(
        _line(
            "2026-09-10T11:59:00+00:00",
            "event=supervision_interval start=2026-09-10T11:59:00+00:00 "
            "end=2026-09-10T12:00:00+00:00 blocked=maybe",
        )
        + _line(
            "2026-09-10T11:59:00+00:00",
            "event=supervision_interval start=2026-09-10T11:00:00+00:00 "
            "end=2026-09-10T12:00:00+00:00 blocked=true",
        )
        + _line(
            "2026-09-10T11:59:00+00:00",
            "event=supervision_interval start=2026-09-10T11:59:00+00:00 "
            "end=2026-09-10T12:00:00 blocked=true",
        )
    )
    text = render_summary(path, now=NOW, days=1)
    assert "session-time: unavailable" in text


def test_unconvertible_timestamp_does_not_break_report(tmp_path: Path, monkeypatch) -> None:
    from agent_while_true import summary

    class BadLocalDate:
        def astimezone(self, zone):
            raise ValueError("year 0 is out of range")

    class LocalDatetime:
        def __new__(cls, *fields):
            return BadLocalDate()

    path = tmp_path / "agent-while-true.log"
    path.write_text("0001-01-01 00:00:00,000 INFO event=resume_sent\n")
    monkeypatch.setattr(summary, "datetime", LocalDatetime)
    text = render_summary(path, now=NOW, days=1)
    assert "sent=0" in text


def test_lines_that_are_not_structured_events_are_skipped(tmp_path: Path) -> None:
    path = tmp_path / "agent-while-true.log"
    path.write_text(
        _line("2026-09-10T10:00:00+00:00", 'event=resume_sent note="unbalanced')
        + _line("2026-09-10T10:00:01+00:00", "")
        + _line("2026-09-10T10:00:02+00:00", "plain words")
        + _line("2026-09-10T10:00:03+00:00", "event= provider=claude")
        + _line("2026-09-10T10:00:04+00:00", "kind=resume_sent")
        + _line("2026-09-10T10:00:05+00:00", "event=resume_sent stray 9bad=1 provider=claude")
    )
    assert "sent=1 " in render_summary(path, now=NOW, days=1)


def test_durations_read_naturally() -> None:
    from agent_while_true.summary import _duration

    assert _duration(-5) == "0s"
    assert _duration(59) == "59s"
    assert _duration(120) == "2m"
    assert _duration(125) == "2m 5s"
    assert _duration(7200) == "2h"
    assert _duration(7260) == "2h 1m"


def test_an_interval_before_the_window_or_without_bounds_is_ignored(tmp_path: Path) -> None:
    path = tmp_path / "agent-while-true.log"
    path.write_text(
        _line(
            "2026-09-10T11:00:00+00:00",
            "event=supervision_interval blocked=true "
            "start=2026-09-09T11:57:00+00:00 end=2026-09-09T11:58:00+00:00",
        )
        + _line("2026-09-10T11:00:01+00:00", "event=supervision_interval blocked=true")
    )
    assert "unavailable" in render_summary(path, now=NOW, days=1)


def test_summary_counts_every_auto_yes_answer_and_whip_crack(tmp_path: Path) -> None:
    session = "session=konsole/org.kde.konsole-1/Sessions/1"
    other = "session=konsole/org.kde.konsole-2/Sessions/1"
    path = tmp_path / "agent-while-true.log"
    path.write_text(
        _line("2026-09-10T10:00:00+00:00", f"event=approval_sent provider=claude {session}")
        + _line("2026-09-10T10:05:00+00:00", f"event=approval_sent provider=claude {session}")
        + _line("2026-09-10T10:06:00+00:00", f"event=approval_sent provider=claude {other}")
        + _line(
            "2026-09-10T10:06:04+00:00",
            f"event=approval_sent provider=claude {other} reason=resent",
        )
        + _line(
            "2026-09-10T10:07:00+00:00",
            f"event=approval_refused provider=claude {other} reason=prompt-changed",
        )
        + _line("2026-09-10T10:08:00+00:00", "event=whip_cracked delivered=2 sessions=3")
        + _line("2026-09-10T10:08:01+00:00", f"event=whip_delivered {session} phrase=4")
        + _line("2026-09-10T10:08:01+00:00", f"event=whip_delivered {other} phrase=9"),
    )

    text = render_summary(path, now=NOW, days=1)

    assert "Auto-yes: approved=3 resent=1 refused=1 sessions=2" in text
    assert "Whip: cracks=1 reminders=2" in text
    assert "konsole-1" not in text


def test_summary_without_operator_input_says_so(tmp_path: Path) -> None:
    path = tmp_path / "agent-while-true.log"
    path.write_text(_line("2026-09-10T10:00:00+00:00", "event=resume_sent provider=claude"))

    text = render_summary(path, now=NOW, days=1)

    assert "Auto-yes: approved=0 resent=0 refused=0 sessions=0" in text
    assert "Whip: cracks=0 reminders=0" in text
