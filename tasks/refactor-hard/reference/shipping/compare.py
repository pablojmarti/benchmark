"""Compare carriers."""

from __future__ import annotations

from shipping import registry
from shipping.rates import Unsupported, quote


def quotes(weight_g: int, zone: str, express: bool = False) -> dict[str, int]:
    """{carrier: price} for every registered carrier that can ship the parcel."""
    out = {}
    for carrier in registry.names():
        try:
            out[carrier] = quote(carrier, weight_g, zone, express)
        except Unsupported:
            continue
    return out


def cheapest(weight_g: int, zone: str, express: bool = False) -> tuple[str, int] | None:
    """(carrier, price) of the cheapest carrier, or None if no carrier can ship it.

    On a tie, the carrier whose name sorts first wins.
    """
    found = quotes(weight_g, zone, express)
    if not found:
        return None
    name = min(sorted(found), key=lambda c: found[c])
    return name, found[name]
