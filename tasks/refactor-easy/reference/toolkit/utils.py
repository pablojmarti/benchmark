"""Backwards-compatible names. New code imports from toolkit.text and toolkit.numeric."""

from toolkit.numeric import clamp, mean, percent, round_half_up
from toolkit.text import normalize_whitespace, title_case, truncate

__all__ = ["clamp", "mean", "normalize_whitespace", "percent", "round_half_up", "title_case", "truncate"]
