"""Carrier registry. Carriers register themselves with @register."""

from __future__ import annotations

from typing import Any

_carriers: dict[str, Any] = {}


def register(cls: type) -> type:
    """Class decorator: register an instance of cls under cls.name."""
    name = cls.name
    if name in _carriers:
        raise ValueError(f"carrier already registered: {name}")
    _carriers[name] = cls()
    return cls


def get(name: str) -> Any:
    try:
        return _carriers[name]
    except KeyError:
        raise ValueError(f"unknown carrier: {name}") from None


def names() -> list[str]:
    return sorted(_carriers)


def unregister(name: str) -> None:
    if name not in _carriers:
        raise ValueError(f"unknown carrier: {name}")
    del _carriers[name]
