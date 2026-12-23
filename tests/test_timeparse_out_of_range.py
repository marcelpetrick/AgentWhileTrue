# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A date or offset outside the calendar is an unknown reset, never a crash."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from agent_while_true import providers
from agent_while_true.providers.timeparse import parse_relative, parse_reset

ZONES = [ZoneInfo("Europe/Berlin"), ZoneInfo("America/New_York"), UTC]
TEXTS = [
    "usage limit reached, resets_at=0001-01-01T00:00:00Z",
    "usage limit reached, resets_at=0001-01-01 00:00 (Asia/Tokyo)",
    "usage limit reached, resets_at=9999-12-31T23:59:59Z",
    "usage limit reached, resets_at=9999-12-31 23:59 (America/New_York)",
    "Usage limit reached, retry in 99999999999h",
    "Usage limit reached, retry in 999999999999999999999s",
    "Usage limit reached, retry in 69900000h",
    f"Usage limit reached, retry in {'9' * 5000}h",
]


@pytest.mark.parametrize("zone", ZONES, ids=["berlin", "new-york", "utc"])
@pytest.mark.parametrize("text", TEXTS, ids=[str(index) for index in range(len(TEXTS))])
def test_an_out_of_range_reset_is_unknown(text: str, zone) -> None:
    now = datetime(2026, 12, 23, 12, 0, tzinfo=zone)

    assert parse_reset(text, now) is None
    for provider in (providers.CLAUDE, providers.CODEX):
        assert provider.recognise([text], now=now).reset_at is None


def test_an_ordinary_offset_and_a_past_date_still_parse() -> None:
    now = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)

    assert parse_relative("retry in 100h", now) == now + timedelta(hours=100)
    assert parse_reset("resets 2025-01-02 10:00 (UTC)", now) == datetime(
        2025, 1, 2, 10, 0, tzinfo=UTC
    )
