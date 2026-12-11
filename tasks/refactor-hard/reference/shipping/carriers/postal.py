from shipping.errors import Unsupported
from shipping.registry import register


@register
class Postal:
    """Letters and small parcels, standard service only, up to 2 kg."""

    name = "postal"

    def quote(self, weight_g: int, zone: str, express: bool) -> int:
        if weight_g > 2000 or express:
            raise Unsupported("postal: max 2000 g, no express")
        base = {"domestic": 350, "eu": 900, "world": 1500}[zone]
        return base + 100 * ((weight_g - 1) // 500)
