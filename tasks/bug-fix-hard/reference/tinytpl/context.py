from __future__ import annotations

from typing import Any

from tinytpl.errors import UndefinedError


class Context:
    """Variables visible while rendering, as a stack of scopes (innermost last)."""

    def __init__(self, data: dict[str, Any] | None = None) -> None:
        self._scopes: list[dict[str, Any]] = [dict(data or {})]

    def push(self) -> None:
        self._scopes.append({})

    def pop(self) -> None:
        if len(self._scopes) == 1:
            raise RuntimeError("cannot pop the root scope")
        self._scopes.pop()

    def define(self, name: str, value: Any) -> None:
        """Create or replace name in the current scope only; outer scopes are untouched."""
        self._scopes[-1][name] = value

    def set(self, name: str, value: Any) -> None:
        """Assign name: update it in the nearest scope that has it, else create it in the current scope."""
        for scope in reversed(self._scopes):
            if name in scope:
                scope[name] = value
                return
        self._scopes[-1][name] = value

    def lookup(self, name: str) -> Any:
        for scope in reversed(self._scopes):
            if name in scope:
                return scope[name]
        raise UndefinedError(name)

    def resolve(self, dotted: str) -> Any:
        """Look up 'a.b.c': a from the scopes, then b and c as dict keys or attributes."""
        first, *rest = dotted.split(".")
        value = self.lookup(first)
        for part in rest:
            if isinstance(value, dict) and part in value:
                value = value[part]
            elif not isinstance(value, dict) and hasattr(value, part):
                value = getattr(value, part)
            else:
                raise UndefinedError(dotted)
        return value
