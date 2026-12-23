# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Parse the reset times that the agent CLIs print.

Machine-readable provider state is always preferred (vision DANGER 12), and this
module is the fallback for when none is available. It is deliberately strict:
anything it cannot parse with confidence returns ``None``, and a ``None`` reset
time means the supervisor waits for a provider signal instead of guessing.
"""

import re
from datetime import MAXYEAR, MINYEAR, UTC, datetime, timedelta, tzinfo
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

#: "resets 8:10pm (Europe/Berlin)" / "Try again at 8:10 PM". Whatever follows the
#: clock in parentheses is taken as its zone, so one that does not resolve - an
#: unknown name, or a name the row end cut off - refuses the reset instead of
#: being read in the host's zone.
_CLOCK_RE = re.compile(
    r"(?P<hour>\d{1,2})[:.](?P<minute>\d{2})\s*(?P<meridiem>am|pm)?"
    r"(?:\s*\((?P<tz>[^()]*)(?:\)|$))?",
    re.IGNORECASE,
)
#: Claude drops zero minutes: "resets 8pm". Without minutes the meridiem is
#: what makes a number a time, so it is required.
_HOUR_RE = re.compile(
    r"\b(?P<hour>\d{1,2})\s*(?P<meridiem>am|pm)\b"
    r"(?:\s*\((?P<tz>[^()]*)(?:\)|$))?",
    re.IGNORECASE,
)
_MONTH_NAMES = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}
_MONTH_DATE_RE = re.compile(
    r"\b(?P<month>Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|"
    r"Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|"
    r"Nov(?:ember)?|Dec(?:ember)?)\s+"
    # Claude writes "Sep 9, 7pm" and names a year only for another year, then
    # with a comma after it. Without a year the comma is required, so a bare
    # "Sep 11th 4:35 AM" stays unsupported and refused.
    r"(?P<day>\d{1,2})(?:st|nd|rd|th)?(?:,\s*|\s+(?=\d{4}\s))"
    r"(?:(?P<year>\d{4}),?\s+)?"
    r"(?P<hour>\d{1,2})(?:[:.](?P<minute>\d{2}))?\s*(?P<meridiem>am|pm)?"
    r"(?:\s*\((?P<tz>[^()]*)(?:\)|$))?",
    re.IGNORECASE,
)
_ISO_DATE_RE = re.compile(
    r"\b(?P<year>\d{4})-(?P<month>\d{2})-(?P<day>\d{2})"
    r"(?:[ T])(?P<hour>\d{1,2})[:.](?P<minute>\d{2})\s*(?P<meridiem>am|pm)?"
    r"(?:\s*\((?P<tz>[^()]*)(?:\)|$))?",
    re.IGNORECASE,
)
#: Enough to tell "this line carries a date" from "this line happens to contain
#: an English word". A month name only counts as dated when a number follows it,
#: because "may", "march" and "august" are ordinary words and treating them as
#: dates discards the only reset time on the line.
_DATED_TEXT_RE = re.compile(
    r"\b(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
    r"Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|"
    r"Dec(?:ember)?)\s+\d|\b\d{4}-\d{2}-\d{2}\b",
    re.IGNORECASE,
)
#: "resets Mon 12:00am". Spelled out in full rather than as a three-letter stem
#: plus a wildcard suffix: "monthly" is not Monday, and a spurious weekday moves
#: the parsed reset up to a week into the future.
_WEEKDAY_RE = re.compile(
    r"\b(?P<weekday>mon(?:day)?|tue(?:s(?:day)?)?|wed(?:nesday)?|"
    r"thu(?:r(?:s(?:day)?)?)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?)\b",
    re.IGNORECASE,
)
#: "resets in 4h51m" / "resets in 90m" / "resets in 45s"
_RELATIVE_RE = re.compile(
    r"\bin\s+(?:(?P<hours>\d+)\s*h)?\s*(?:(?P<minutes>\d+)\s*m(?!s))?\s*(?:(?P<seconds>\d+)\s*s)?",
    re.IGNORECASE,
)

#: Keyed by the first three letters, which every accepted spelling shares.
_WEEKDAYS = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}

DAYS_PER_WEEK = 7
NOON = 12
HOURS_PER_DAY = 24
MINUTES_PER_HOUR = 60
#: No usage window reaches this far, so a yearless date beyond it is last year's.
MAX_YEARLESS_AHEAD = timedelta(days=180)


def _local_zone() -> ZoneInfo | None:
    """Resolve the host's zone without adding a runtime dependency."""
    try:
        target = Path("/etc/localtime").resolve()
        parts = target.parts
        if "zoneinfo" not in parts:
            # A copy instead of a link has no name but carries the same rules.
            with target.open("rb") as rules:
                return ZoneInfo.from_file(rules)
        return ZoneInfo("/".join(parts[parts.index("zoneinfo") + 1 :]))
    except OSError, ValueError, ZoneInfoNotFoundError:
        return None


def _zone(name: str | None, fallback: datetime) -> tzinfo | None:
    """The zone a clock was printed in, or ``None`` for an unresolvable name."""
    if name is None:
        # The supervisor intentionally keeps its internal clock in UTC. Provider
        # prompts without a zone, however, display the user's local wall clock.
        # Preserve an explicitly supplied IANA zone in tests/callers and resolve
        # the machine zone when the caller uses datetime.UTC. Without a readable
        # zone the system's own offset still beats reading a local clock as UTC.
        if isinstance(fallback.tzinfo, ZoneInfo):
            return fallback.tzinfo
        return _local_zone() or fallback.astimezone().tzinfo
    try:
        return ZoneInfo(name)
    except OSError, ZoneInfoNotFoundError, ValueError:
        return None


def _later_pass(clock: datetime) -> datetime:
    """The later instant a wall clock can name.

    In the hour a clock change repeats, a printed clock does not say which pass
    it means; the earlier one could be up to an hour before the reset.
    """
    passes = (clock.replace(fold=0), clock.replace(fold=1))
    return max(passes, key=lambda moment: moment.astimezone(UTC))


def _in_calendar(moment: datetime) -> datetime | None:
    """``moment``, unless a zone change or a grace period could leave the calendar."""
    return moment if MINYEAR < moment.year < MAXYEAR else None


def _apply_meridiem(hour: int, meridiem: str | None) -> int | None:
    if meridiem is None:
        return hour if 0 <= hour < HOURS_PER_DAY else None
    lowered = meridiem.lower()
    if not 1 <= hour <= NOON:
        return None
    if lowered == "am":
        return 0 if hour == NOON else hour
    return hour if hour == NOON else hour + NOON


def parse_relative(text: str, now: datetime) -> datetime | None:
    """Parse ``resets in 4h51m`` style text into an absolute instant."""
    match = _RELATIVE_RE.search(text)
    if match is None or not any(match.group(name) for name in ("hours", "minutes", "seconds")):
        return None
    try:
        delta = timedelta(
            hours=int(match.group("hours") or 0),
            minutes=int(match.group("minutes") or 0),
            seconds=int(match.group("seconds") or 0),
        )
        return _in_calendar(now + delta) if delta else None
    except OverflowError, ValueError:
        return None


def _parse_explicit_date(text: str, now: datetime) -> tuple[bool, datetime | None]:
    """Return whether dated text was present and its exact instant if valid."""
    match = _MONTH_DATE_RE.search(text) or _ISO_DATE_RE.search(text)
    if match is None:
        return _DATED_TEXT_RE.search(text) is not None, None
    if match.group("minute") is None and match.group("meridiem") is None:
        return True, None
    hour = _apply_meridiem(int(match.group("hour")), match.group("meridiem"))
    minute = int(match.group("minute") or 0)
    if hour is None or minute >= MINUTES_PER_HOUR:
        return True, None
    zone = _zone(match.group("tz"), now)
    if zone is None:
        return True, None
    try:
        month_text = match.group("month")
        month = int(month_text) if month_text.isdigit() else _MONTH_NAMES[month_text[:3].lower()]
        year = match.group("year")
        candidate = datetime(
            int(year) if year else now.astimezone(zone).year,
            month,
            int(match.group("day")),
            hour,
            minute,
            tzinfo=zone,
        )
        # "Dec 31" still on screen in January names the reset that has passed.
        if not year and candidate - now > MAX_YEARLESS_AHEAD:
            candidate = candidate.replace(year=candidate.year - 1)
        return True, _in_calendar(_later_pass(candidate).astimezone(now.tzinfo))
    except KeyError, OverflowError, ValueError:
        return True, None


def parse_reset(
    text: str,
    now: datetime,
    *,
    same_day: bool = False,
    horizon: timedelta | None = None,
) -> datetime | None:
    """Parse a reset instant out of one line of provider output.

    Handles these supported shapes:

    - ``resets 8:10pm (Europe/Berlin)`` - a clock time, optionally with a zone;
    - ``resets Mon 12:00am`` - a clock time on the next occurrence of a weekday;
    - ``resets in 4h51m`` - a relative offset.
    - ``Sep 10, 2026 9:52 PM`` or ``2026-09-10 21:52`` - an explicit date.

    An undated clock that has passed rolls forward; callers must anchor repeated
    observations to the first sighting. Explicit dates never roll forward.

    ``same_day`` is for a provider that prints a bare clock only when the reset
    falls on the day it printed it and a full date otherwise (Codex): a bare
    clock already past then has passed today and does not roll to tomorrow.

    ``horizon`` bounds how far ahead of its printing a bare clock can lie (a
    five-hour window): a passed clock whose roll would land beyond it has passed,
    and one still ahead today but beyond it is yesterday's, seen after midnight.
    """
    dated, explicit = _parse_explicit_date(text, now)
    if dated:
        return explicit

    if (relative := parse_relative(text, now)) is not None:
        return relative

    clock = _CLOCK_RE.search(text) or _HOUR_RE.search(text)
    if clock is None:
        return None
    hour = _apply_meridiem(int(clock.group("hour")), clock.group("meridiem"))
    minute = int(clock.groupdict().get("minute") or 0)
    if hour is None or minute >= MINUTES_PER_HOUR:
        return None

    zone = _zone(clock.group("tz"), now)
    if zone is None:
        return None
    reference = now.astimezone(zone)
    candidate = _later_pass(reference.replace(hour=hour, minute=minute, second=0, microsecond=0))
    # Compared in UTC: within one zone Python compares wall clocks, which cannot
    # tell the two passes of a repeated hour apart.
    instant = now.astimezone(UTC)
    passed = candidate.astimezone(UTC) <= instant
    tomorrow = _later_pass(candidate + timedelta(days=1))

    weekday = _WEEKDAY_RE.search(text)
    if weekday is not None:
        target = _WEEKDAYS[weekday.group("weekday")[:3].lower()]
        ahead = (target - candidate.weekday()) % DAYS_PER_WEEK
        if ahead == 0 and passed:
            ahead = DAYS_PER_WEEK
        candidate = _later_pass(candidate + timedelta(days=ahead))
    elif (
        passed
        and not same_day
        and (horizon is None or tomorrow.astimezone(UTC) - instant <= horizon)
    ):
        candidate = tomorrow
    elif horizon is not None and candidate.astimezone(UTC) - instant > horizon:
        candidate = _later_pass(candidate - timedelta(days=1))

    return candidate.astimezone(now.tzinfo)
