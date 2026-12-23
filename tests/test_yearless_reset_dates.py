# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A reset date printed without a year is read across the turn of the year."""

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest

from agent_while_true.providers.timeparse import parse_reset

BERLIN = ZoneInfo("Europe/Berlin")


def test_a_december_reset_first_seen_in_january_has_passed() -> None:
    now = datetime(2027, 1, 1, 10, 0, tzinfo=BERLIN)

    assert parse_reset("resets Dec 31, 7pm (Europe/Berlin)", now) == datetime(
        2026, 12, 31, 19, 0, tzinfo=BERLIN
    )


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("resets Jan 8, 7pm (UTC)", datetime(2027, 1, 8, 19, 0, tzinfo=UTC)),
        ("resets Feb 1, 7pm (UTC)", datetime(2027, 2, 1, 19, 0, tzinfo=UTC)),
        # A printed year is never second-guessed.
        ("resets Dec 31, 2027, 7pm (UTC)", datetime(2027, 12, 31, 19, 0, tzinfo=UTC)),
    ],
)
def test_a_plausible_or_explicit_year_is_kept(text: str, expected: datetime) -> None:
    assert parse_reset(text, datetime(2027, 1, 1, 10, 0, tzinfo=UTC)) == expected
