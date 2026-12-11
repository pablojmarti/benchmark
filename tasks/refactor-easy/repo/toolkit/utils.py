"""Assorted helpers."""

from __future__ import annotations

import re
from collections.abc import Iterable
from decimal import ROUND_HALF_UP, Decimal

_SMALL_WORDS = frozenset({"a", "an", "and", "as", "at", "but", "by", "for", "in", "of", "on", "or", "the", "to"})


def _require_non_negative(name: str, value: int) -> None:
    if value < 0:
        raise ValueError(f"{name} must not be negative, got {value}")


def truncate(text: str, width: int, ellipsis: str = "…") -> str:
    """Cut text to at most width characters, ending with ellipsis if it was cut."""
    _require_non_negative("width", width)
    if len(text) <= width:
        return text
    if width <= len(ellipsis):
        return ellipsis[:width]
    return text[: width - len(ellipsis)] + ellipsis


def normalize_whitespace(text: str) -> str:
    """Collapse every run of whitespace to one space and strip the ends."""
    return re.sub(r"\s+", " ", text).strip()


def title_case(text: str) -> str:
    """Title-case text, keeping small words lowercase except at the start and end."""
    words = normalize_whitespace(text).lower().split(" ")
    out = []
    for i, word in enumerate(words):
        if 0 < i < len(words) - 1 and word in _SMALL_WORDS:
            out.append(word)
        else:
            out.append(word[:1].upper() + word[1:])
    return " ".join(out)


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
