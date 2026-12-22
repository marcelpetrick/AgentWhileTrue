# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A printed reset is never read early because of its zone or a clock change."""

import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from agent_while_true.providers import timeparse
from agent_while_true.providers.timeparse import parse_reset

BERLIN = ZoneInfo("Europe/Berlin")
NOON = datetime(2026, 12, 22, 12, 0, tzinfo=BERLIN)


@pytest.fixture
def new_york_process(monkeypatch):
    monkeypatch.setenv("TZ", "America/New_York")
    time.tzset()
    yield
    monkeypatch.undo()
    time.tzset()


def _localtime(monkeypatch, target: Path) -> None:
    monkeypatch.setattr(timeparse, "Path", lambda _value: target)


def test_an_unreadable_host_zone_uses_the_systems_offset(monkeypatch, new_york_process) -> None:
    """The supervisor's own clock is UTC; a local clock must not be read in it."""
    monkeypatch.setattr(timeparse, "_local_zone", lambda: None)
    now = datetime(2026, 12, 21, 18, 0, tzinfo=UTC)

    for text in ("try again at 3:36 PM", "try again at Dec 21st, 2026 3:36 PM"):
        assert parse_reset(text, now, same_day=True) == datetime(2026, 12, 21, 20, 36, tzinfo=UTC)


def test_a_copied_localtime_file_still_carries_the_hosts_rules(monkeypatch, tmp_path) -> None:
    """Some hosts copy the zone file instead of linking it; its content is enough."""
    copied = tmp_path / "localtime"
    copied.write_bytes(Path("/usr/share/zoneinfo/America/New_York").read_bytes())
    _localtime(monkeypatch, copied)

    # A reset beyond the November clock change needs the rules, not today's offset.
    now = datetime(2026, 10, 31, 18, 0, tzinfo=UTC)
    assert parse_reset("resets Nov 2, 3pm", now) == datetime(2026, 11, 2, 20, 0, tzinfo=UTC)


def test_a_damaged_localtime_file_names_no_zone(monkeypatch, tmp_path) -> None:
    damaged = tmp_path / "localtime"
    damaged.write_bytes(b"not a zone file")
    _localtime(monkeypatch, damaged)

    assert timeparse._local_zone() is None


@pytest.mark.parametrize(
    ("text", "kwargs"),
    [
        ("try again at 2:10 AM", {"same_day": True}),
        ("try again at Oct 25th, 2026 2:10 AM", {}),
        ("resets Sun 2:10am", {}),
        ("resets 2:10am", {"horizon": timedelta(hours=6)}),
    ],
    ids=["same-day", "dated", "weekday", "five-hour"],
)
def test_a_clock_in_the_repeated_hour_means_its_later_pass(monkeypatch, text, kwargs) -> None:
    monkeypatch.setattr(timeparse, "_local_zone", lambda: BERLIN)
    now = datetime(2026, 10, 25, 0, 50, tzinfo=UTC)  # 02:50 CEST, before the clock goes back

    assert parse_reset(text, now, **kwargs) == datetime(2026, 10, 25, 1, 10, tzinfo=UTC)


def test_a_clock_past_in_both_passes_rolls_to_tomorrow(monkeypatch) -> None:
    monkeypatch.setattr(timeparse, "_local_zone", lambda: BERLIN)
    now = datetime(2026, 10, 25, 1, 50, tzinfo=UTC)  # 02:50 CET, the second pass

    assert parse_reset("resets 2:10am", now) == datetime(2026, 10, 26, 1, 10, tzinfo=UTC)


def test_a_clock_skipped_in_spring_is_read_after_the_change(monkeypatch) -> None:
    monkeypatch.setattr(timeparse, "_local_zone", lambda: BERLIN)
    now = datetime(2026, 3, 29, 0, 30, tzinfo=UTC)

    assert parse_reset("resets 2:30am", now) == datetime(2026, 3, 29, 1, 30, tzinfo=UTC)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("resets 8:10pm (UTC)", datetime(2026, 12, 22, 20, 10, tzinfo=UTC)),
        ("resets 8pm (UTC)", datetime(2026, 12, 22, 20, 0, tzinfo=UTC)),
        (
            "resets 8:10pm (America/Argentina/Buenos_Aires)",
            datetime(2026, 12, 22, 23, 10, tzinfo=UTC),
        ),
        ("resets 8:10pm (Etc/GMT+3)", datetime(2026, 12, 22, 23, 10, tzinfo=UTC)),
        ("resets Dec 24, 7pm (UTC)", datetime(2026, 12, 24, 19, 0, tzinfo=UTC)),
        ("resets 2026-12-24 19:00 (UTC)", datetime(2026, 12, 24, 19, 0, tzinfo=UTC)),
    ],
)
def test_every_iana_zone_name_is_read(text: str, expected: datetime) -> None:
    assert parse_reset(text, NOON) == expected


@pytest.mark.parametrize(
    "zone", ["Mars/Olympus", "America", "XYZ", "../etc/passwd", "your local time", "Europe/", ""]
)
@pytest.mark.parametrize("clock", ["8:10pm", "8pm", "Dec 24, 7pm", "2026-12-24 19:00"])
def test_a_named_zone_that_cannot_be_resolved_is_no_reset(clock: str, zone: str) -> None:
    """Reading it in the host's zone would be a guess, hours early at worst."""
    assert parse_reset(f"resets {clock} ({zone})", NOON) is None


def test_a_zone_name_cut_off_by_the_row_end_is_no_reset() -> None:
    assert parse_reset("resets 8:10pm (America/", NOON) is None
