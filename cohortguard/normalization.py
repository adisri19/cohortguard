"""Strict calendar date, age arithmetic, and finite decimal parsing."""

from __future__ import annotations

import calendar
import re
from datetime import date
from decimal import Decimal, InvalidOperation

# Matches YYYY-MM-DD with optional [T| ]HH:MM:SS[.ffffff][Z|±HH:MM]
_ISO_DATE_RE = re.compile(
    r"^(?P<year>\d{4})-(?P<month>\d{2})-(?P<day>\d{2})"
    r"(?:[T ](?P<hour>\d{2}):(?P<minute>\d{2}):(?P<second>\d{2})"
    r"(?:\.(?P<frac>\d{1,9}))?"
    r"(?P<tz>Z|[+-]\d{2}:\d{2})?)?$"
)

# Strict finite decimal: optional +/-, digits with optional decimal point, optional exponent.
# Rejects NaN, Inf, commas, spaces inside number.
_DECIMAL_RE = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")


def parse_calendar_date(raw: str) -> tuple[date | None, bool, str | None]:
    """Parse an ISO date or timestamp into its as-written local calendar date.

    Returns (parsed_date, was_trimmed, error_reason).
    Never converts timezone offsets to UTC.
    """
    trimmed = raw.strip()
    was_trimmed = trimmed != raw
    if not trimmed:
        return None, was_trimmed, "MISSING_REQUIRED_DATE"

    match = _ISO_DATE_RE.match(trimmed)
    if not match:
        return None, was_trimmed, "INVALID_DATE"

    year = int(match.group("year"))
    month = int(match.group("month"))
    day = int(match.group("day"))

    try:
        parsed_date = date(year, month, day)
    except ValueError:
        return None, was_trimmed, "INVALID_DATE"

    hour_str = match.group("hour")
    if hour_str is not None:
        hour = int(hour_str)
        minute = int(match.group("minute"))
        second = int(match.group("second"))
        if not (0 <= hour <= 23 and 0 <= minute <= 59 and 0 <= second <= 59):
            return None, was_trimmed, "INVALID_DATE"
        tz = match.group("tz")
        if tz is not None and tz != "Z":
            tz_h = int(tz[1:3])
            tz_m = int(tz[4:6])
            if not (0 <= tz_h <= 23 and 0 <= tz_m <= 59):
                return None, was_trimmed, "INVALID_DATE"

    return parsed_date, was_trimmed, None


def eighteenth_birthday(birth_date: date) -> date:
    """Return the exact 18th-birthday calendar date with Feb 29 clamped to Feb 28 in non-leap years."""
    target_year = birth_date.year + 18
    if birth_date.month == 2 and birth_date.day == 29 and not calendar.isleap(target_year):
        return date(target_year, 2, 28)
    return date(target_year, birth_date.month, birth_date.day)


def is_adult_at(birth_date: date, event_date: date) -> bool:
    """Return True if event_date is on or after the patient's 18th birthday."""
    return event_date >= eighteenth_birthday(birth_date)


def parse_finite_decimal(raw: str) -> tuple[Decimal | None, bool, str | None]:
    """Parse a finite decimal string without float rounding.

    Returns (decimal_value, was_trimmed, error_reason).
    """
    trimmed = raw.strip()
    was_trimmed = trimmed != raw
    if not trimmed:
        return None, was_trimmed, "MISSING_REQUIRED_VALUE"

    if not _DECIMAL_RE.match(trimmed):
        lowered = trimmed.lower()
        if lowered in {"nan", "+nan", "-nan", "inf", "+inf", "-inf", "infinity", "+infinity", "-infinity"}:
            return None, was_trimmed, "NONFINITE_VALUE"
        return None, was_trimmed, "INVALID_NUMERIC_VALUE"

    try:
        val = Decimal(trimmed)
    except InvalidOperation:
        return None, was_trimmed, "INVALID_NUMERIC_VALUE"

    if not val.is_finite():
        return None, was_trimmed, "NONFINITE_VALUE"

    return val, was_trimmed, None
