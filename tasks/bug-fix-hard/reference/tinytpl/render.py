from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from tinytpl.context import Context
from tinytpl.errors import TemplateSyntaxError
from tinytpl.lexer import tokenize
from tinytpl.parser import For, If, Set, Text, Var, parse

FILTERS = {
    "upper": lambda v: str(v).upper(),
    "lower": lambda v: str(v).lower(),
    "title": lambda v: str(v).title(),
    "length": len,
}

_INT = re.compile(r"-?\d+")
_NAME = re.compile(r"[A-Za-z_]\w*(\.\w+)*")


@dataclass(frozen=True)
class LoopInfo:
    index: int
    length: int

    @property
    def first(self) -> bool:
        return self.index == 1

    @property
    def last(self) -> bool:
        return self.index == self.length


def render(template: str, data: dict[str, Any] | None = None) -> str:
    """Render template with the variables in data."""
    return _render(parse(tokenize(template)), Context(data))


def _render(nodes: list, ctx: Context) -> str:
    out = []
    for node in nodes:
        if isinstance(node, Text):
            out.append(node.text)
        elif isinstance(node, Var):
            value = evaluate(node.expr, ctx)
            for name in node.filters:
                if name not in FILTERS:
                    raise TemplateSyntaxError(f"unknown filter {name!r}")
                value = FILTERS[name](value)
            out.append(str(value))
        elif isinstance(node, For):
            items = list(ctx.resolve(node.iterable))
            ctx.push()
            try:
                for index, item in enumerate(items, start=1):
                    ctx.define(node.var, item)
                    ctx.define("loop", LoopInfo(index, len(items)))
                    out.append(_render(node.body, ctx))
            finally:
                ctx.pop()
        elif isinstance(node, If):
            out.append(_render(node.body if _truthy(node.cond, ctx) else node.orelse, ctx))
        elif isinstance(node, Set):
            ctx.set(node.name, evaluate(node.expr, ctx))
    return "".join(out)


def evaluate(expr: str, ctx: Context) -> Any:
    """Evaluate 'atom (+ atom)*' where an atom is an int, a "string" or a dotted name."""
    parts = [p.strip() for p in expr.split("+")]
    value = _atom(parts[0], ctx)
    for part in parts[1:]:
        value = value + _atom(part, ctx)
    return value


def _atom(text: str, ctx: Context) -> Any:
    if _INT.fullmatch(text):
        return int(text)
    if len(text) >= 2 and text[0] == text[-1] == '"':
        return text[1:-1]
    if _NAME.fullmatch(text):
        return ctx.resolve(text)
    raise TemplateSyntaxError(f"bad expression: {text!r}")


def _truthy(cond: str, ctx: Context) -> bool:
    if cond.startswith("not "):
        return not evaluate(cond[4:].strip(), ctx)
    return bool(evaluate(cond, ctx))
