from __future__ import annotations

import re
from dataclasses import dataclass

_TAG = re.compile(r"({{.*?}}|{%.*?%})", re.S)


@dataclass(frozen=True)
class Token:
    kind: str  # "text", "var" or "block"
    value: str
    line: int


def tokenize(source: str) -> list[Token]:
    """Split template source into text, {{ var }} and {% block %} tokens."""
    tokens = []
    line = 1
    for part in _TAG.split(source):
        if not part:
            continue
        if part.startswith("{{"):
            tokens.append(Token("var", part[2:-2].strip(), line))
        elif part.startswith("{%"):
            tokens.append(Token("block", part[2:-2].strip(), line))
        else:
            tokens.append(Token("text", part, line))
        line += part.count("\n")
    return tokens
