"""A shopping cart. All amounts are integer cents."""

from __future__ import annotations

SHIPPING_CENTS = 499
FREE_SHIPPING_FROM = 5000  # cents, after discount
CODES = ("SAVE10", "FLAT5")


class Cart:
    def __init__(self) -> None:
        self._items: dict[str, list[int]] = {}  # sku -> [price_cents, qty]
        self._code: str | None = None

    def add(self, sku: str, price_cents: int, qty: int = 1) -> None:
        """Add qty units of sku at price_cents each.

        Adding a sku that is already in the cart increases its quantity; the price must
        match the existing one. Raises ValueError if qty < 1, price_cents < 0, or the
        price differs from the price already in the cart.
        """
        if qty < 1:
            raise ValueError("qty must be at least 1")
        if price_cents < 0:
            raise ValueError("price must not be negative")
        if sku in self._items:
            if self._items[sku][0] != price_cents:
                raise ValueError(f"price of {sku} differs from the price in the cart")
            self._items[sku][1] += qty
        else:
            self._items[sku] = [price_cents, qty]

    def remove(self, sku: str, qty: int | None = None) -> None:
        """Remove qty units of sku, or all of them if qty is None.

        An item whose quantity reaches 0 is removed from the cart entirely.
        Raises KeyError if sku isn't in the cart, ValueError if qty < 1 or qty is
        more than the quantity in the cart.
        """
        if sku not in self._items:
            raise KeyError(sku)
        if qty is None:
            del self._items[sku]
            return
        if qty < 1 or qty > self._items[sku][1]:
            raise ValueError("invalid quantity to remove")
        self._items[sku][1] -= qty
        if self._items[sku][1] == 0:
            del self._items[sku]

    def items(self) -> list[tuple[str, int, int]]:
        """(sku, qty, price_cents) for every item, sorted by sku."""
        return [(sku, qty, price) for sku, (price, qty) in sorted(self._items.items())]

    def item_count(self) -> int:
        """Total number of units in the cart."""
        return sum(qty for _, qty, _ in self.items())

    def subtotal(self) -> int:
        """Sum of price * qty over all items, before discount and shipping."""
        return sum(price * qty for _, qty, price in self.items())

    def apply_code(self, code: str) -> None:
        """Apply a discount code, replacing any code applied before.

        "SAVE10": 10% off the subtotal, rounded down to a whole cent (a discount of
                  199.9 cents is 199 cents).
        "FLAT5":  500 cents off, but never more than the subtotal.
        Codes are case-sensitive. Raises ValueError for any other code.
        """
        if code not in CODES:
            raise ValueError(f"unknown code: {code}")
        self._code = code

    def discount(self) -> int:
        """Discount in cents from the applied code (0 if none)."""
        subtotal = self.subtotal()
        if self._code == "SAVE10":
            return -(-subtotal * 10 // 100)
        if self._code == "FLAT5":
            return min(500, subtotal)
        return 0

    def shipping(self) -> int:
        """Shipping in cents: 0 for an empty cart, 0 if subtotal - discount is at least
        5000 cents, otherwise 499 cents."""
        if not self._items:
            return 0
        if self.subtotal() - self.discount() >= FREE_SHIPPING_FROM:
            return 0
        return SHIPPING_CENTS

    def total(self) -> int:
        """subtotal - discount + shipping."""
        return self.subtotal() - self.discount() + self.shipping()
