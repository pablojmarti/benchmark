"""Build plain-text report rows."""

from __future__ import annotations

from toolkit.numeric import clamp, mean, percent
from toolkit.text import normalize_whitespace, title_case, truncate


def format_row(label: str, part: float, whole: float, width: int = 20) -> str:
    """'Label ..........  33.3%' style row with the label cut to width."""
    name = truncate(title_case(normalize_whitespace(label)), width)
    return f"{name:<{width}} {percent(part, whole):>7}"


def progress_bar(fraction: float, width: int = 10) -> str:
    """'[####------]' for fraction 0.4; fraction is clamped to 0..1."""
    filled = round(clamp(fraction, 0.0, 1.0) * width)
    return "[" + "#" * filled + "-" * (width - filled) + "]"


def summary(scores: list[float]) -> str:
    return f"n={len(scores)} mean={mean(scores):.2f}"
