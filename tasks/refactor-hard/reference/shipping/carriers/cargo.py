from shipping.errors import Unsupported
from shipping.registry import register


@register
class Cargo:
    """Freight: from 1 kg. 1.50 per full kg; zone multiplier; express +50% (rounded down)."""

    name = "cargo"

    def quote(self, weight_g: int, zone: str, express: bool) -> int:
        if weight_g < 1000:
            raise Unsupported("cargo: min 1000 g")
        price = (2000 + (weight_g // 1000) * 150) * {"domestic": 1, "eu": 2, "world": 3}[zone]
        if express:
            price += price // 2
        return price
