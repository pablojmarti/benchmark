"""Number helpers."""

from __future__ import annotations

from collections.abc import Iterable
from decimal import ROUND_HALF_UP, Decimal

from toolkit._checks import _require_non_negative


def clamp(value: float, low: float, high: float) -> float:
    """Limit value to the range [low, high]."""
    if low > high:
        raise ValueError("low must not be greater than high")
    return max(low, min(high, value))


def round_half_up(value: float, digits: int = 0) -> float:
    """Round with halves going away from zero (2.5 -> 3), unlike round()."""
    _require_non_negative("digits", digits)
    quantum = Decimal(1).scaleb(-digits)
    return float(Decimal(str(value)).quantize(quantum, rounding=ROUND_HALF_UP))


def percent(part: float, whole: float, digits: int = 1) -> str:
    """Format part/whole as a percentage string: percent(1, 3) == '33.3%'."""
    if whole == 0:
        return "n/a"
    return f"{round_half_up(100 * part / whole, digits):.{digits}f}%"


def mean(values: Iterable[float]) -> float:
    """Arithmetic mean. Raises ValueError for no values."""
    items = list(values)
    if not items:
        raise ValueError("mean of no values")
    return sum(items) / len(items)
