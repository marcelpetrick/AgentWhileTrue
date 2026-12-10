# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Pins the explained reason text and how far back the activity feed reads."""

from pathlib import Path

from agent_while_true.event_display import explain_reason, read_activity_history

_ROUTINE = "event=supervision_interval seconds=60\n"


def test_known_reasons_carry_guidance_and_their_id() -> None:
    assert explain_reason("quota-stale") == (
        "Quota evidence is too old; waiting for a fresh sample [quota-stale]"
    )
    assert explain_reason("observe-mode") == "Observe mode: no input is sent [observe-mode]"
    assert explain_reason("not-a-known-reason") == "not-a-known-reason"
    assert explain_reason("") == ""


def test_the_feed_reads_at_least_two_hundred_rows_back(tmp_path: Path) -> None:
    path = tmp_path / "events.log"
    path.write_text("event=approval_sent\n" + _ROUTINE * 199)
    assert read_activity_history(path, limit=1) == ["event=approval_sent"]
    path.write_text("event=approval_sent\n" + _ROUTINE * 200)
    assert read_activity_history(path, limit=1) == []


def test_the_feed_reads_ten_rows_per_requested_entry(tmp_path: Path) -> None:
    path = tmp_path / "events.log"
    path.write_text("event=approval_sent\n" + _ROUTINE * 299)
    assert read_activity_history(path, limit=30) == ["event=approval_sent"]
    path.write_text("event=approval_sent\n" + _ROUTINE * 300)
    assert read_activity_history(path, limit=30) == []


def test_the_feed_keeps_the_newest_entries_and_only_drops_whole_routine_tokens(
    tmp_path: Path,
) -> None:
    path = tmp_path / "events.log"
    rows = [f"event=resume_sent attempt={index}" for index in range(5)]
    path.write_text(
        "\n".join([*rows, "x event=supervision_interval_extra", "event=supervision_interval"])
        + "\n"
    )
    assert read_activity_history(path, limit=3) == [
        rows[3],
        rows[4],
        "x event=supervision_interval_extra",
    ]
    assert read_activity_history(path) == [*rows, "x event=supervision_interval_extra"]
    assert read_activity_history(path, limit=-1) == []
