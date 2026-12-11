"""Text helpers."""

from __future__ import annotations

import re

from toolkit._checks import _require_non_negative

_SMALL_WORDS = frozenset({"a", "an", "and", "as", "at", "but", "by", "for", "in", "of", "on", "or", "the", "to"})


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
