from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Subscription:
    """A recurring charge.

    name: label shown in reports
    amount_cents: amount charged each time, in cents
    first_billed: date of the first charge; later charges fall on the same day of the month
    every_months: months between charges (1 = monthly, 3 = quarterly, 12 = yearly)
    """

    name: str
    amount_cents: int
    first_billed: date
    every_months: int = 1

    def __post_init__(self) -> None:
        if self.amount_cents < 0:
            raise ValueError("amount_cents must not be negative")
        if self.every_months < 1:
            raise ValueError("every_months must be at least 1")
