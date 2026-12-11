"""Shipping prices per carrier."""

from __future__ import annotations

ZONES = ("domestic", "eu", "world")


class Unsupported(Exception):
    """The carrier can't ship this parcel."""


def quote(carrier: str, weight_g: int, zone: str, express: bool = False) -> int:
    """Price in cents for shipping weight_g grams to zone with carrier.

    Raises ValueError for weight_g <= 0, an unknown zone or an unknown carrier,
    and Unsupported if the carrier can't ship the parcel.
    """
    if weight_g <= 0:
        raise ValueError("weight must be positive")
    if zone not in ZONES:
        raise ValueError(f"unknown zone: {zone}")

    if carrier == "postal":
        # Letters and small parcels, standard service only, up to 2 kg.
        if weight_g > 2000 or express:
            raise Unsupported("postal: max 2000 g, no express")
        base = {"domestic": 350, "eu": 900, "world": 1500}[zone]
        return base + 100 * ((weight_g - 1) // 500)
    elif carrier == "swiftship":
        # Courier: no world zone. 15 cents per full 100 g, EU costs 1.5x, express +8.00.
        if zone == "world":
            raise Unsupported("swiftship: domestic and eu only")
        price = 600 + (weight_g // 100) * 15
        if zone == "eu":
            price = price * 3 // 2
        if express:
            price += 800
        return price
    elif carrier == "cargo":
        # Freight: from 1 kg. 1.50 per full kg; zone multiplier; express +50% (rounded down).
        if weight_g < 1000:
            raise Unsupported("cargo: min 1000 g")
        price = (2000 + (weight_g // 1000) * 150) * {"domestic": 1, "eu": 2, "world": 3}[zone]
        if express:
            price += price // 2
        return price
    else:
        raise ValueError(f"unknown carrier: {carrier}")
