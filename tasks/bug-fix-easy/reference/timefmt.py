"""Parse and format human-readable durations like '1h30m' or '45s'."""

from __future__ import annotations

import re

_UNITS = {"h": 3600, "m": 60, "s": 1}
_ORDER = "hms"
_TOKEN = re.compile(r"(\d+)([hms])")


def parse_duration(text: str) -> int:
    """Return the number of seconds in a duration string such as '1h30m' or '2h 5s'.

    Units are h, m and s. Each unit may appear at most once, in that order.
    Whitespace is ignored and units are case-insensitive.
    Raises ValueError for empty or malformed input.
    """
    compact = "".join(text.split()).lower()
    if not compact:
        raise ValueError("empty duration")
    total = 0
    pos = 0
    last_unit = None
    for match in _TOKEN.finditer(compact):
        if match.start() != pos:
            raise ValueError(f"unexpected text in duration: {text!r}")
        number, unit = match.groups()
        if last_unit is not None and _ORDER.index(unit) <= _ORDER.index(last_unit):
            raise ValueError(f"unit {unit!r} repeated or out of order in {text!r}")
        total += int(number) * _UNITS[unit]
        last_unit = unit
        pos = match.end()
    if pos != len(compact):
        raise ValueError(f"unexpected text in duration: {text!r}")
    return total


def format_duration(seconds: int) -> str:
    """Return the shortest duration string for a number of seconds.

    Examples: 45 -> '45s', 90 -> '1m30s', 5400 -> '1h30m', 0 -> '0s'.
    Raises ValueError for negative input.
    """
    if seconds < 0:
        raise ValueError("negative duration")
    if seconds == 0:
        return "0s"
    hours = seconds // 3600
    minutes = (seconds % 3600) // 60
    secs = seconds % 60
    parts = []
    if hours:
        parts.append(f"{hours}h")
    if minutes:
        parts.append(f"{minutes}m")
    if secs:
        parts.append(f"{secs}s")
    return "".join(parts)
