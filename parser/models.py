from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class FeedOffer:
    external_id: str
    shop_name: str
    title: str
    category: str
    url: str
    image_url: Optional[str]
    price: float
    in_stock: bool
    # Ціна «до знижки» з фіду (<oldprice> / <old_price>), якщо магазин її дає.
    # Дозволяє знаходити знижки в перший же день, не чекаючи 30 днів історії.
    old_price: Optional[float] = None
