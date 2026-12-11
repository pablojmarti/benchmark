from shipping.errors import Unsupported
from shipping.registry import register


@register
class SwiftShip:
    """Courier: no world zone. 15 cents per full 100 g, EU costs 1.5x, express +8.00."""

    name = "swiftship"

    def quote(self, weight_g: int, zone: str, express: bool) -> int:
        if zone == "world":
            raise Unsupported("swiftship: domestic and eu only")
        price = 600 + (weight_g // 100) * 15
        if zone == "eu":
            price = price * 3 // 2
        if express:
            price += 800
        return price
