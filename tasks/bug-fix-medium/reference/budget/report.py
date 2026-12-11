from __future__ import annotations

import calendar
from datetime import date

from budget.dates import month_bounds
from budget.models import Subscription
from budget.schedule import occurrences


def monthly_totals(subs: list[Subscription], year: int) -> dict[int, int]:
    """Return {month: total cents charged in that month} for months 1..12 of year."""
    totals = {}
    for month in range(1, 13):
        first, last = month_bounds(year, month)
        totals[month] = sum(
            sub.amount_cents for sub in subs for _ in occurrences(sub, first, last)
        )
    return totals


def format_report(subs: list[Subscription], year: int) -> str:
    """Return a plain-text report: one line per month, then a total line.

    Example line: 'Jan 2027      19.98'
    """
    totals = monthly_totals(subs, year)
    lines = [
        f"{calendar.month_abbr[m]} {year} {totals[m] / 100:>10.2f}" for m in range(1, 13)
    ]
    lines.append(f"Total    {sum(totals.values()) / 100:>10.2f}")
    return "\n".join(lines)


def charges_between(subs: list[Subscription], start: date, end: date) -> list[tuple[date, str, int]]:
    """Return (date, name, cents) for every charge between start and end, sorted by date then name."""
    rows = [(d, s.name, s.amount_cents) for s in subs for d in occurrences(s, start, end)]
    return sorted(rows)
