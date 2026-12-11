from __future__ import annotations

import calendar
from datetime import date


def add_months(d: date, months: int) -> date:
    """Return the date `months` months after d (months >= 0).

    If d's day doesn't exist in the target month, the result is the last day of
    that month: add_months(date(2027, 1, 31), 1) == date(2027, 2, 28).
    """
    if months < 0:
        raise ValueError("months must not be negative")
    index = d.month - 1 + months
    year = d.year + index // 12
    month = index % 12 + 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def month_bounds(year: int, month: int) -> tuple[date, date]:
    """Return the first and last day of a month."""
    last = calendar.monthrange(year, month)[1]
    return date(year, month, 1), date(year, month, last)
