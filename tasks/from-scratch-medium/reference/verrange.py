"""Check version numbers against version ranges."""

from __future__ import annotations

import re
from dataclasses import dataclass

_PART = re.compile(r"0|[1-9]\d*")
_COMPARATOR = re.compile(r"(>=|<=|>|<|=|~|\^)?(.*)")
_WILD = ("x", "*")


@dataclass(frozen=True, order=True)
class Version:
    major: int
    minor: int
    patch: int

    def __str__(self) -> str:
        return f"{self.major}.{self.minor}.{self.patch}"


def _parts(text: str, allow_wild: bool) -> list[int | None]:
    """Split '1.2.x' into [1, 2, None]; None is a wildcard."""
    pieces = text.split(".")
    if not 1 <= len(pieces) <= 3:
        raise ValueError(f"invalid version: {text!r}")
    out: list[int | None] = []
    for piece in pieces:
        if allow_wild and piece in _WILD:
            out.append(None)
        elif _PART.fullmatch(piece):
            if out and out[-1] is None:
                raise ValueError(f"wildcards must be trailing: {text!r}")
            out.append(int(piece))
        else:
            raise ValueError(f"invalid version: {text!r}")
    return out


def _version(nums: list[int]) -> Version:
    padded = nums + [0] * (3 - len(nums))
    return Version(*padded)


def parse_version(text: str) -> Version:
    return _version(_parts(text, allow_wild=False))  # type: ignore[arg-type]


def _prefix(nums: list[int]) -> list[tuple[str, Version]]:
    """Range for a partial version: [1, 2] -> >=1.2.0 <1.3.0; [] -> any."""
    if not nums:
        return []
    return [(">=", _version(nums)), ("<", _version(nums[:-1] + [nums[-1] + 1]))]


def _comparator(token: str) -> list[tuple[str, Version]]:
    m = _COMPARATOR.fullmatch(token)
    op, rest = m.group(1) or "", m.group(2)
    parts = _parts(rest, allow_wild=True)
    nums = [p for p in parts if p is not None]
    if len(nums) < len(parts) and op not in ("", "="):
        raise ValueError(f"operator {op!r} can't be used with a wildcard: {token!r}")
    if op in (">=", "<=", ">", "<"):
        return [(op, _version(nums))]
    if op in ("", "="):
        return [("=", _version(nums))] if len(nums) == 3 else _prefix(nums)
    if op == "~":
        if len(nums) == 3:
            return [(">=", _version(nums)), ("<", Version(nums[0], nums[1] + 1, 0))]
        return _prefix(nums)
    # caret
    bump = next((i for i, p in enumerate(nums) if p != 0), len(nums) - 1)
    return [(">=", _version(nums)), ("<", _version(nums[:bump] + [nums[bump] + 1]))]


def _parse_range(text: str) -> list[list[tuple[str, Version]]]:
    if not text.strip():
        raise ValueError("empty range")
    sets = []
    for chunk in text.split("||"):
        tokens = chunk.split()
        if not tokens:
            raise ValueError(f"empty set in range {text!r}")
        sets.append([c for token in tokens for c in _comparator(token)])
    return sets


_CHECKS = {
    ">=": lambda v, b: v >= b,
    "<=": lambda v, b: v <= b,
    ">": lambda v, b: v > b,
    "<": lambda v, b: v < b,
    "=": lambda v, b: v == b,
}


def _matches(version: Version, sets: list[list[tuple[str, Version]]]) -> bool:
    return any(all(_CHECKS[op](version, bound) for op, bound in s) for s in sets)


def satisfies(version: str, range_text: str) -> bool:
    sets = _parse_range(range_text)
    return _matches(parse_version(version), sets)


def max_satisfying(versions: list[str], range_text: str) -> str | None:
    sets = _parse_range(range_text)
    parsed = [(text, parse_version(text)) for text in versions]
    best: tuple[str, Version] | None = None
    for text, version in parsed:
        if _matches(version, sets) and (best is None or version > best[1]):
            best = (text, version)
    return best[0] if best else None
