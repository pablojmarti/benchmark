"""Find free time in a day's calendar.

All times are whole minutes since midnight. Intervals are half-open (start, end):
(540, 600) is 09:00 up to, but not including, 10:00.
"""

from __future__ import annotations

Interval = tuple[int, int]


def merge(busy: list[Interval]) -> list[Interval]:
    """Merge busy intervals into a sorted list of non-overlapping intervals.

    The input may be in any order. Intervals that overlap, contain one another or
    touch (one ends exactly where the next starts) are merged into one.
    Raises ValueError if any interval has end <= start.
    """
    for start, end in busy:
        if end <= start:
            raise ValueError(f"invalid interval: {(start, end)}")
    merged: list[Interval] = []
    for start, end in sorted(busy):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def free_slots(busy: list[Interval], day_start: int, day_end: int, min_minutes: int = 30) -> list[Interval]:
    """Free intervals between day_start and day_end that no busy interval covers.

    busy is as for merge(); busy intervals may lie partly or fully outside the day.
    Returns sorted (start, end) intervals inside [day_start, day_end). Only gaps that
    are at least min_minutes long are returned; a gap of exactly min_minutes counts.
    Raises ValueError if day_end <= day_start, if min_minutes < 1, or (via merge) if
    a busy interval is invalid.
    """
    if day_end <= day_start:
        raise ValueError("day_end must be after day_start")
    if min_minutes < 1:
        raise ValueError("min_minutes must be at least 1")
    gaps: list[Interval] = []
    cursor = day_start
    for start, end in merge(busy):
        if end <= cursor:
            continue
        if start >= day_end:
            break
        if start > cursor:
            gaps.append((cursor, start))
        cursor = max(cursor, end)
    if cursor < day_end:
        gaps.append((cursor, day_end))
    return [(a, b) for a, b in gaps if b - a >= min_minutes]


def first_fit(busy: list[Interval], day_start: int, day_end: int, duration: int) -> int | None:
    """Earliest start time for a meeting of `duration` minutes, or None if it fits nowhere.

    Raises ValueError if duration < 1, and otherwise like free_slots.
    """
    if duration < 1:
        raise ValueError("duration must be at least 1")
    found = free_slots(busy, day_start, day_end, min_minutes=duration)
    return found[0][0] if found else None
