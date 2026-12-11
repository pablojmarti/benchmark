"""Turn text into URL slugs."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Container

_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def _words(text: str) -> list[str]:
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return [w for w in _NON_ALNUM.split(ascii_text.lower()) if w]


def _fit(words: list[str], separator: str, max_length: int | None) -> str:
    """Join as many whole words as fit in max_length; hard-cut the first word if none fit."""
    if max_length is None:
        return separator.join(words)
    out = ""
    for word in words:
        candidate = word if not out else out + separator + word
        if len(candidate) > max_length:
            break
        out = candidate
    if not out and words:
        out = words[0][:max_length]
    return out


def _check(max_length: int | None) -> None:
    if max_length is not None and max_length < 1:
        raise ValueError("max_length must be at least 1")


def slugify(text: str, separator: str = "-", max_length: int | None = None) -> str:
    """Turn text into a slug: 'Héllo, World!' -> 'hello-world'.

    Accents are dropped, letters are lowercased, and every run of other
    characters becomes one separator. Returns '' if nothing usable is left.
    With max_length, keep as many whole words as fit; if none fit, cut the first word.
    """
    _check(max_length)
    return _fit(_words(text), separator, max_length)


def unique_slug(
    text: str, existing: Container[str], separator: str = "-", max_length: int | None = None
) -> str:
    """slugify(text), with '-2', '-3', ... appended if needed so the result isn't in existing.

    With max_length, the result including the suffix is at most max_length characters.
    Raises ValueError if text has no characters usable in a slug, or if there is no
    room for the base before a needed suffix.
    """
    _check(max_length)
    words = _words(text)
    base = _fit(words, separator, max_length)
    if not base:
        raise ValueError("text has no characters usable in a slug")
    if base not in existing:
        return base
    n = 2
    while True:
        suffix = f"{separator}{n}"
        room = None if max_length is None else max_length - len(suffix)
        if room is not None and room < 1:
            raise ValueError("max_length is too small for a unique slug")
        candidate = _fit(words, separator, room) + suffix
        if candidate not in existing:
            return candidate
        n += 1
