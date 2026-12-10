# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Pin reset-time parsing at its exact hour, minute, second and zone boundaries."""

import time
from datetime import UTC, datetime, timedelta
from pathlib import PurePosixPath
from zoneinfo import ZoneInfo

import pytest

from agent_while_true.providers import timeparse
from agent_while_true.providers.timeparse import parse_relative, parse_reset

BERLIN = ZoneInfo("Europe/Berlin")
TOKYO = ZoneInfo("Asia/Tokyo")
ZUTC = ZoneInfo("UTC")


@pytest.fixture
def host_in_tokyo(monkeypatch):
    """Give the process a host zone that differs from every zone the tests use."""
    monkeypatch.setenv("TZ", "Asia/Tokyo")
    time.tzset()
    yield
    monkeypatch.undo()
    time.tzset()


def test_a_24_hour_clock_accepts_midnight_and_rejects_hour_24() -> None:
    now = datetime(2026, 9, 10, 12, 0, tzinfo=BERLIN)
    assert parse_reset("resets 0:30", now) == datetime(2026, 9, 11, 0, 30, tzinfo=BERLIN)
    assert parse_reset("resets 23:59", now) == datetime(2026, 9, 10, 23, 59, tzinfo=BERLIN)
    assert parse_reset("resets 24:00", now) is None
    assert parse_reset("resets 25:00", now) is None


def test_minute_sixty_is_rejected_not_wrapped() -> None:
    now = datetime(2026, 9, 10, 12, 0, tzinfo=BERLIN)
    assert parse_reset("resets 8:60", now) is None
    assert parse_reset("resets 8:59pm", now) == datetime(2026, 9, 10, 20, 59, tzinfo=BERLIN)


def test_one_oclock_is_the_smallest_meridiem_hour() -> None:
    now = datetime(2026, 9, 10, 9, 0, tzinfo=BERLIN)
    assert parse_reset("resets 1pm", now) == datetime(2026, 9, 10, 13, 0, tzinfo=BERLIN)
    assert parse_reset("resets 1:15am", now) == datetime(2026, 9, 11, 1, 15, tzinfo=BERLIN)
    assert parse_reset("resets 0:15am", now) is None


def test_a_clock_exactly_now_rolls_to_tomorrow() -> None:
    now = datetime(2026, 9, 10, 20, 10, tzinfo=BERLIN)
    assert parse_reset("resets 8:10pm", now) == datetime(2026, 9, 11, 20, 10, tzinfo=BERLIN)
    assert parse_reset("resets 8:10pm", now, same_day=True) == now


def test_a_weekday_clock_exactly_now_is_next_week() -> None:
    now = datetime(2026, 9, 7, 12, 0, tzinfo=BERLIN)  # a Monday
    assert parse_reset("resets Mon 12:00pm", now) == datetime(2026, 9, 14, 12, 0, tzinfo=BERLIN)
    later = datetime(2026, 9, 7, 11, 59, tzinfo=BERLIN)
    assert parse_reset("resets Mon 12:00pm", later) == datetime(2026, 9, 7, 12, 0, tzinfo=BERLIN)


def test_sub_minute_precision_of_now_is_dropped() -> None:
    now = datetime(2026, 9, 10, 12, 0, 5, 123456, tzinfo=BERLIN)
    result = parse_reset("resets 8:10pm", now)
    assert result == datetime(2026, 9, 10, 20, 10, tzinfo=BERLIN)
    assert (result.second, result.microsecond) == (0, 0)


def test_a_named_zone_is_honoured_over_the_callers_zone() -> None:
    now = datetime(2026, 9, 10, 0, 0, tzinfo=ZUTC)
    assert parse_reset("resets 8:10pm (Asia/Tokyo)", now) == datetime(
        2026, 9, 10, 20, 10, tzinfo=TOKYO
    )


def test_a_clock_result_is_in_the_callers_zone(host_in_tokyo) -> None:
    now = datetime(2026, 9, 10, 12, 0, tzinfo=UTC)
    result = parse_reset("resets 8:10pm (Europe/Berlin)", now)
    assert result == datetime(2026, 9, 10, 18, 10, tzinfo=UTC)
    assert result.tzinfo is UTC


def test_an_explicit_date_result_is_in_the_callers_zone(host_in_tokyo) -> None:
    now = datetime(2026, 9, 1, 12, 0, tzinfo=UTC)
    result = parse_reset("resets Sep 10, 9:52pm (Europe/Berlin)", now)
    assert result == datetime(2026, 9, 10, 19, 52, tzinfo=UTC)
    assert result.tzinfo is UTC


def test_a_yearless_date_takes_the_year_in_its_own_zone(host_in_tokyo) -> None:
    # 20:00 UTC on New Year's Eve is already 2027 in Tokyo but still 2026 in Berlin.
    now = datetime(2026, 12, 31, 20, 0, tzinfo=UTC)
    result = parse_reset("resets Jan 1, 9:00am (Europe/Berlin)", now)
    assert result == datetime(2026, 1, 1, 9, 0, tzinfo=BERLIN)


def test_a_date_without_minute_or_meridiem_is_dated_but_unparsed() -> None:
    now = datetime(2026, 9, 1, 12, 0, tzinfo=BERLIN)
    assert parse_reset("resets Sep 9, 7 or later 8:10pm", now) is None


def test_a_date_with_an_impossible_hour_does_not_fall_back_to_a_clock() -> None:
    now = datetime(2026, 9, 1, 12, 0, tzinfo=BERLIN)
    assert parse_reset("resets Sep 9, 13pm or later 8:10pm", now) is None
    assert parse_reset("resets Sep 9, 7:60pm or later 8:10pm", now) is None


def test_relative_seconds_and_hour_only_offsets() -> None:
    now = datetime(2026, 9, 10, 12, 0, tzinfo=BERLIN)
    assert parse_relative("resets in 45s", now) == now + timedelta(seconds=45)
    assert parse_relative("resets in 2h", now) == now + timedelta(hours=2)
    assert parse_relative("resets in 1h5s", now) == now + timedelta(hours=1, seconds=5)


def test_the_local_zone_is_read_from_the_localtime_link(monkeypatch) -> None:
    class FakePath:
        def __init__(self, value: str) -> None:
            self.value = value

        def resolve(self) -> PurePosixPath:
            if self.value != "/etc/localtime":
                raise OSError(self.value)
            return PurePosixPath("/usr/share/zoneinfo/America/Argentina/Buenos_Aires")

    monkeypatch.setattr(timeparse, "Path", FakePath)
    assert timeparse._local_zone() == ZoneInfo("America/Argentina/Buenos_Aires")
