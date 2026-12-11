from __future__ import annotations

from collections.abc import Iterator
from datetime import date

from budget.dates import add_months
from budget.models import Subscription


def occurrences(sub: Subscription, start: date, end: date) -> Iterator[date]:
    """Yield every billing date of sub between start and end, inclusive, in order."""
    step = 0
    while True:
        when = add_months(sub.first_billed, step * sub.every_months)
        if when > end:
            return
        if when >= start:
            yield when
        step += 1
