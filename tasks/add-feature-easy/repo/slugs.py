"""Turn text into URL slugs."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Container

_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def _words(text: str) -> list[str]:
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return [w for w in _NON_ALNUM.split(ascii_text.lower()) if w]


def slugify(text: str, separator: str = "-") -> str:
    """Turn text into a slug: 'Héllo, World!' -> 'hello-world'.

    Accents are dropped, letters are lowercased, and every run of other
    characters becomes one separator. Returns '' if nothing usable is left.
    """
    return separator.join(_words(text))


def unique_slug(text: str, existing: Container[str], separator: str = "-") -> str:
    """slugify(text), with '-2', '-3', ... appended if needed so the result isn't in existing.

    Raises ValueError if text has no characters usable in a slug.
    """
    base = slugify(text, separator)
    if not base:
        raise ValueError("text has no characters usable in a slug")
    if base not in existing:
        return base
    n = 2
    while f"{base}{separator}{n}" in existing:
        n += 1
    return f"{base}{separator}{n}"
