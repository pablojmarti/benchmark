"""Shipping prices: validate the request and ask the registered carrier."""

from __future__ import annotations

from shipping import registry
from shipping.errors import Unsupported

__all__ = ["ZONES", "Unsupported", "quote"]

ZONES = ("domestic", "eu", "world")


def quote(carrier: str, weight_g: int, zone: str, express: bool = False) -> int:
    """Price in cents for shipping weight_g grams to zone with carrier.

    Raises ValueError for weight_g <= 0, an unknown zone or an unknown carrier,
    and Unsupported if the carrier can't ship the parcel.
    """
    if weight_g <= 0:
        raise ValueError("weight must be positive")
    if zone not in ZONES:
        raise ValueError(f"unknown zone: {zone}")
    return registry.get(carrier).quote(weight_g, zone, express)
