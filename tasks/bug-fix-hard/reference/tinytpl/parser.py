from __future__ import annotations

import re
from dataclasses import dataclass, field

from tinytpl.errors import TemplateSyntaxError
from tinytpl.lexer import Token


@dataclass
class Text:
    text: str


@dataclass
class Var:
    expr: str
    filters: list[str] = field(default_factory=list)


@dataclass
class For:
    var: str
    iterable: str
    body: list


@dataclass
class If:
    cond: str
    body: list
    orelse: list


@dataclass
class Set:
    name: str
    expr: str


_FOR = re.compile(r"for\s+([A-Za-z_]\w*)\s+in\s+(\S+)")
_SET = re.compile(r"set\s+([A-Za-z_]\w*)\s*=\s*(.+)")


def parse(tokens: list[Token]) -> list:
    nodes, _ = _parse_until(tokens, 0, ())
    return nodes


def _parse_until(tokens: list[Token], i: int, enders: tuple[str, ...]) -> tuple[list, int]:
    nodes: list = []
    while i < len(tokens):
        tok = tokens[i]
        if tok.kind == "text":
            nodes.append(Text(tok.value))
            i += 1
            continue
        if tok.kind == "var":
            expr, *filters = [p.strip() for p in tok.value.split("|")]
            if not expr:
                raise TemplateSyntaxError(f"line {tok.line}: empty {{{{ }}}}")
            nodes.append(Var(expr, filters))
            i += 1
            continue
        word = tok.value.split()[0] if tok.value else ""
        if word in enders:
            return nodes, i
        if word == "for":
            m = _FOR.fullmatch(tok.value)
            if not m:
                raise TemplateSyntaxError(f"line {tok.line}: bad for tag: {tok.value!r}")
            body, i = _parse_until(tokens, i + 1, ("endfor",))
            nodes.append(For(m[1], m[2], body))
            i += 1
        elif word == "if":
            cond = tok.value[2:].strip()
            if not cond:
                raise TemplateSyntaxError(f"line {tok.line}: if without a condition")
            body, i = _parse_until(tokens, i + 1, ("else", "endif"))
            orelse: list = []
            if tokens[i].value == "else":
                orelse, i = _parse_until(tokens, i + 1, ("endif",))
            nodes.append(If(cond, body, orelse))
            i += 1
        elif word == "set":
            m = _SET.fullmatch(tok.value)
            if not m:
                raise TemplateSyntaxError(f"line {tok.line}: bad set tag: {tok.value!r}")
            nodes.append(Set(m[1], m[2].strip()))
            i += 1
        else:
            raise TemplateSyntaxError(f"line {tok.line}: unexpected tag {word!r}")
    if enders:
        raise TemplateSyntaxError(f"unclosed block: expected {{% {enders[-1]} %}}")
    return nodes, i
