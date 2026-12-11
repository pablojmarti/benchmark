"""A tiny spreadsheet engine."""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass

_CELL = re.compile(r"([A-Za-z])([1-9]\d{0,2})")
_NUMBER_TEXT = re.compile(r"-?\d+(\.\d+)?")
_TOKEN = re.compile(r"\s*(?:(\d+(?:\.\d+)?)|([A-Za-z]+\d*)|(.))")
_FUNCS = {"SUM": sum, "MIN": min, "MAX": max}


def _name(cell: str) -> str:
    if not isinstance(cell, str) or not _CELL.fullmatch(cell):
        raise ValueError(f"invalid cell name: {cell!r}")
    return cell.upper()


@dataclass(frozen=True)
class _Err:
    code: str


class _Fail(Exception):
    def __init__(self, code: str) -> None:
        self.code = code


# --- parsing -------------------------------------------------------------------------
# AST nodes: ("num", x) ("ref", "A1") ("neg", n) ("bin", op, a, b) ("call", fn, [args]) ("range", a, b)


def _literal_number(text: str) -> int | float:
    return float(text) if "." in text else int(text)


class _Parser:
    def __init__(self, src: str) -> None:
        self.tokens: list[tuple[str, str]] = []
        pos = 0
        src = src.rstrip()
        while pos < len(src):
            m = _TOKEN.match(src, pos)
            if m.group(1):
                self.tokens.append(("num", m.group(1)))
            elif m.group(2):
                self.tokens.append(("word", m.group(2)))
            else:
                self.tokens.append(("op", m.group(3)))
            pos = m.end()
        self.i = 0

    def peek(self) -> tuple[str, str] | None:
        return self.tokens[self.i] if self.i < len(self.tokens) else None

    def take(self, value: str | None = None) -> tuple[str, str]:
        tok = self.peek()
        if tok is None or (value is not None and tok[1] != value):
            raise _Fail("#PARSE!")
        self.i += 1
        return tok

    def parse(self):
        node = self.expr()
        if self.peek() is not None:
            raise _Fail("#PARSE!")
        return node

    def expr(self):
        node = self.term()
        while self.peek() in (("op", "+"), ("op", "-")):
            op = self.take()[1]
            node = ("bin", op, node, self.term())
        return node

    def term(self):
        node = self.unary()
        while self.peek() in (("op", "*"), ("op", "/")):
            op = self.take()[1]
            node = ("bin", op, node, self.unary())
        return node

    def unary(self):
        if self.peek() == ("op", "-"):
            self.take()
            return ("neg", self.unary())
        return self.primary()

    def primary(self):
        tok = self.peek()
        if tok is None:
            raise _Fail("#PARSE!")
        kind, value = tok
        if kind == "num":
            self.take()
            return ("num", _literal_number(value))
        if kind == "op" and value == "(":
            self.take()
            node = self.expr()
            self.take(")")
            return node
        if kind == "word":
            self.take()
            if self.peek() == ("op", "("):
                return self.call(value)
            return self.ref(value)
        raise _Fail("#PARSE!")

    def ref(self, word: str):
        if not re.fullmatch(r"[A-Za-z]+\d+", word):
            raise _Fail("#PARSE!")
        if not _CELL.fullmatch(word):
            raise _Fail("#REF!")
        return ("ref", word.upper())

    def call(self, name: str):
        if not name.isalpha():
            raise _Fail("#PARSE!")
        self.take("(")
        args = [self.arg()]
        while self.peek() == ("op", ","):
            self.take()
            args.append(self.arg())
        self.take(")")
        if name.upper() not in _FUNCS:
            raise _Fail("#NAME?")
        return ("call", name.upper(), args)

    def arg(self):
        start = self.i
        tok = self.peek()
        if tok and tok[0] == "word" and self.i + 1 < len(self.tokens) and self.tokens[self.i + 1] == ("op", ":"):
            first = self.ref(self.take()[1])[1]
            self.take(":")
            tok2 = self.take()
            if tok2[0] != "word":
                raise _Fail("#PARSE!")
            second = self.ref(tok2[1])[1]
            return ("range", first, second)
        self.i = start
        return self.expr()


def _range_cells(a: str, b: str) -> list[str]:
    c1, r1 = a[0], int(a[1:])
    c2, r2 = b[0], int(b[1:])
    cols = range(min(ord(c1), ord(c2)), max(ord(c1), ord(c2)) + 1)
    rows = range(min(r1, r2), max(r1, r2) + 1)
    return [f"{chr(c)}{r}" for r in rows for c in cols]


# --- sheet ---------------------------------------------------------------------------


class Sheet:
    def __init__(self) -> None:
        self._text: dict[str, str] = {}

    def set(self, cell: str, text: str) -> None:
        cell = _name(cell)
        if text == "":
            self._text.pop(cell, None)
        else:
            self._text[cell] = text

    def text(self, cell: str) -> str:
        return self._text.get(_name(cell), "")

    def get(self, cell: str):
        cell = _name(cell)
        old = sys.getrecursionlimit()
        sys.setrecursionlimit(max(old, 100_000))
        try:
            value = self._value(cell, {}, set())
        finally:
            sys.setrecursionlimit(old)
        return value.code if isinstance(value, _Err) else value

    def _value(self, cell: str, memo: dict, stack: set):
        if cell in memo:
            return memo[cell]
        raw = self._text.get(cell)
        if raw is None:
            return None
        if not raw.startswith("="):
            stripped = raw.strip()
            value = _literal_number(stripped) if _NUMBER_TEXT.fullmatch(stripped) else raw
        else:
            if cell in stack:
                return _Err("#CYCLE!")
            stack.add(cell)
            try:
                value = self._formula(raw[1:], memo, stack)
            finally:
                stack.discard(cell)
        memo[cell] = value
        return value

    def _formula(self, src: str, memo: dict, stack: set):
        try:
            tree = _Parser(src).parse()
        except _Fail as e:
            return _Err(e.code)
        cycle = False

        def number(cell: str):
            nonlocal cycle
            v = self._value(cell, memo, stack)
            if isinstance(v, _Err):
                if v.code == "#CYCLE!":
                    cycle = True
                raise _Fail(v.code)
            return v

        def ev(node):
            kind = node[0]
            if kind == "num":
                return node[1]
            if kind == "ref":
                v = number(node[1])
                if v is None:
                    return 0
                if isinstance(v, str):
                    raise _Fail("#VALUE!")
                return v
            if kind == "neg":
                return -ev(node[1])
            if kind == "bin":
                a, b = ev(node[2]), ev(node[3])
                op = node[1]
                if op == "+":
                    return a + b
                if op == "-":
                    return a - b
                if op == "*":
                    return a * b
                if b == 0:
                    raise _Fail("#DIV/0!")
                return a / b
            # call
            values = []
            for arg in node[2]:
                if arg[0] == "range":
                    for cell in _range_cells(arg[1], arg[2]):
                        v = number(cell)
                        if v is not None and not isinstance(v, str):
                            values.append(v)
                else:
                    values.append(ev(arg))
            return _FUNCS[node[1]](values) if values else 0

        # Evaluate every reference so a cycle anywhere in the formula wins over other errors.
        try:
            result = ev(tree)
        except _Fail as e:
            result = _Err(e.code)
        if isinstance(result, _Err) and not cycle and self._reaches_cycle(tree, memo, stack):
            return _Err("#CYCLE!")
        return _Err("#CYCLE!") if cycle else result

    def _reaches_cycle(self, tree, memo, stack) -> bool:
        """After another error, check whether any referenced cell is #CYCLE! (cycle beats other errors)."""
        refs: list[str] = []

        def walk(node):
            if node[0] == "ref":
                refs.append(node[1])
            elif node[0] == "range":
                refs.extend(_range_cells(node[1], node[2]))
            elif node[0] == "neg":
                walk(node[1])
            elif node[0] == "bin":
                walk(node[2])
                walk(node[3])
            elif node[0] == "call":
                for arg in node[2]:
                    walk(arg)

        walk(tree)
        for cell in refs:
            v = self._value(cell, memo, stack)
            if isinstance(v, _Err) and v.code == "#CYCLE!":
                return True
        return False
