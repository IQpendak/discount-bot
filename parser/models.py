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
