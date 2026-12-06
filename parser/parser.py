import asyncio
import html
from datetime import datetime, timedelta, timezone
from statistics import median
from typing import Awaitable, Callable, Iterable, Optional, Sequence

import httpx
from lxml import etree
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from database.crud import (
    create_delayed_post,
    create_price_history,
    create_product,
    get_active_vips,
    get_product_by_external_id,
    get_price_history,
    update_product_price,
)
from database.database import async_session
from database.models import Product, User

from .models import FeedOffer


VipDelivery = Callable[
    [Sequence[User], str, FeedOffer],
    Awaitable[None],
]


class FeedParseError(Exception):
    pass


def _text(element: Optional[etree._Element], default: str = "") -> str:
    if element is None:
        return default
    return (element.text or "").strip() or default


def _element_text(
    offer: etree._Element,
    tag_name: str,
) -> str:
    direct = offer.find(tag_name)
    if direct is not None:
        return _text(direct)

    for element in offer.iter():
        if element.tag.rpartition("}")[2] == tag_name:
            return _text(element)
    return ""


def _parse_price(text: str) -> Optional[float]:
    text = (text or "").strip()
    if not text:
        return None
    try:
        value = float(text.replace(" ", "").replace("\xa0", "").replace(",", "."))
    except ValueError:
        return None
    return value if value > 0 else None


def _offer_old_price(offer_element: etree._Element) -> Optional[float]:
    """Магазинська «стара ціна» — теги називаються по-різному в різних фідах."""
    for tag in ("oldprice", "old_price", "oldPrice", "priceOld", "old"):
        value = _parse_price(_element_text(offer_element, tag))
        if value is not None:
            return value
    return None


def parse_feed(xml_data: bytes, source_name: str = "") -> list[FeedOffer]:
    try:
        root = etree.fromstring(
            xml_data,
            parser=etree.XMLParser(resolve_entities=False, no_network=True),
        )
    except etree.XMLSyntaxError as exc:
        raise FeedParseError(f"Invalid XML feed: {exc}") from exc

    shop_name = ""
    shop_element = next(
        (
            element
            for element in root.iter()
            if element.tag.rpartition("}")[2] in {"shop", "catalog"}
        ),
        None,
    )
    if shop_element is not None:
        name_element = next(
            (
                element
                for element in shop_element.iter()
                if element.tag.rpartition("}")[2] == "name"
                and element.getparent() is not None
                and element.getparent().tag.rpartition("}")[2] in {"shop", "catalog"}
            ),
            None,
        )
        if name_element is not None:
            shop_name = _text(name_element)
    shop_name = shop_name or source_name

    categories: dict[str, str] = {}
    for element in root.iter():
        if element.tag.rpartition("}")[2] == "category":
            category_id = element.get("id")
            category_name = _text(element)
            if category_id:
                categories[category_id] = category_name

    offers: list[FeedOffer] = []
    for offer_element in root.iter():
        if offer_element.tag.rpartition("}")[2] != "offer":
            continue

        available = offer_element.get("available")
        if available is not None and available.lower() not in {"true", "1", "yes"}:
            continue

        offer_id = (offer_element.get("id") or "").strip()
        title = _element_text(offer_element, "name")
        price_text = _element_text(offer_element, "price")
        url = _element_text(offer_element, "url")
        picture = _element_text(offer_element, "picture")
        category_id = _element_text(offer_element, "categoryId")

        if not offer_id or not title or not url:
            continue

        price = _parse_price(price_text)
        if price is None:
            continue
        old_price = _offer_old_price(offer_element)
        if old_price is not None and old_price <= price:
            old_price = None

        offers.append(
            FeedOffer(
                external_id=f"{shop_name}:{offer_id}",
                shop_name=shop_name,
                title=title,
                category=categories.get(category_id, category_id),
                url=url,
                image_url=picture or None,
                price=price,
                in_stock=True,
                old_price=old_price,
            )
        )

    return offers


async def fetch_feed(
    url: str,
    *,
    timeout: float = 30.0,
    client: Optional[httpx.AsyncClient] = None,
) -> bytes:
    owns_client = client is None
    http_client = client or httpx.AsyncClient(
        follow_redirects=True,
        timeout=httpx.Timeout(timeout),
    )
    try:
        response = await http_client.get(url)
        response.raise_for_status()
        return response.content
    except httpx.TimeoutException as exc:
        raise FeedParseError(f"Timeout while loading feed {url}") from exc
    except httpx.HTTPError as exc:
        raise FeedParseError(f"HTTP error while loading feed {url}: {exc}") from exc
    finally:
        if owns_client:
            await http_client.aclose()


def calculate_median_30_days(
    price_history: Iterable,
    now: Optional[datetime] = None,
) -> Optional[float]:
    cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=30)
    prices = []
    for record in price_history:
        recorded_at = record.recorded_at
        if recorded_at.tzinfo is None:
            recorded_at = recorded_at.replace(tzinfo=timezone.utc)
        if recorded_at >= cutoff:
            prices.append(float(record.price))
    if len(prices) < 3:
        return None
    return float(median(prices))


def format_deal_message(
    offer: FeedOffer,
    median_price: float,
) -> str:
    discount = max(0.0, (1.0 - offer.price / median_price) * 100)
    savings = median_price - offer.price
    safe_title = html.escape(offer.title)
    return (
        f"<b>{safe_title}</b>\n"
        f"Стара ціна: <s>{median_price:.2f} грн</s>\n"
        f"Нова ціна: <b>{offer.price:.2f} грн</b>\n"
        f"Знижка: <b>{discount:.0f}%</b> • Економія: <b>{savings:.2f} грн</b>"
    )


def should_add_price_history(
    product: Product,
    new_price: float,
    latest_recorded_at: Optional[datetime],
    now: datetime,
) -> bool:
    if abs(float(product.current_price) - new_price) > 1e-9:
        return True
    if latest_recorded_at is None:
        return True
    if latest_recorded_at.tzinfo is None:
        latest_recorded_at = latest_recorded_at.replace(tzinfo=timezone.utc)
    return now - latest_recorded_at > timedelta(hours=24)


async def process_offer(
    session: AsyncSession,
    offer: FeedOffer,
    *,
    now: Optional[datetime] = None,
    vip_delivery: Optional[VipDelivery] = None,
    notify: bool = True,
) -> Optional[tuple[Product, float]]:
    now = now or datetime.now(timezone.utc)
    product = await get_product_by_external_id(session, offer.external_id)

    if product is None:
        product = await create_product(
            session,
            external_id=offer.external_id,
            shop_name=offer.shop_name,
            title=offer.title,
            category=offer.category,
            url=offer.url,
            image_url=offer.image_url,
            current_price=offer.price,
            in_stock=offer.in_stock,
        )
        await create_price_history(
            session,
            product_id=product.id,
            price=offer.price,
            recorded_at=now,
        )
        is_new = True
    else:
        is_new = False

    cutoff = now - timedelta(days=30)
    if not is_new:
        history = await get_price_history(
            session,
            product.id,
            since=cutoff,
        )
        latest_recorded_at = history[0].recorded_at if history else None

        if should_add_price_history(
            product,
            offer.price,
            latest_recorded_at,
            now,
        ):
            await create_price_history(
                session,
                product_id=product.id,
                price=offer.price,
                recorded_at=now,
            )

        await update_product_price(
            session,
            product.id,
            current_price=offer.price,
            in_stock=offer.in_stock,
            title=offer.title,
            url=offer.url,
            image_url=offer.image_url,
        )

    history = await get_price_history(
        session,
        product.id,
        since=cutoff,
    )
    median_price = calculate_median_30_days(history, now)
    # Якщо історії достатньо, вона є надійнішою базою. Стару ціну з фіда
    # використовуємо тільки для нового товару без 30-денної медіани.
    baseline = median_price if median_price is not None else offer.old_price
    if baseline is None:
        return None
    if offer.price <= 0 or not offer.in_stock:
        return None
    if offer.price > baseline * 0.70:
        return None
    if not notify:
        # Ліміт угод за прохід вичерпано: ціну збережено, але не спамимо.
        return None

    if product.last_notified_at is not None:
        last_notified_at = product.last_notified_at
        if last_notified_at.tzinfo is None:
            last_notified_at = last_notified_at.replace(tzinfo=timezone.utc)
        if now - last_notified_at <= timedelta(days=7):
            return None

    message_text = format_deal_message(offer, baseline)
    await create_delayed_post(
        session,
        product_id=product.id,
        message_text=message_text,
        image_url=offer.image_url,
        affiliate_url=offer.url,
        publish_at=now + timedelta(minutes=30),
        is_published=False,
    )
    await update_product_price(
        session,
        product.id,
        current_price=offer.price,
        in_stock=offer.in_stock,
        last_notified_at=now,
    )

    if vip_delivery is not None:
        active_vips = await get_active_vips(session, now)
        await vip_delivery(active_vips, message_text, offer)

    return product, baseline


def _discount_ratio(offer: FeedOffer) -> float:
    """Чим менше відношення ціни до бази, тим глибша знижка (0.25 = −75%)."""
    if offer.old_price and offer.old_price > 0 and offer.price > 0:
        return offer.price / offer.old_price
    return 1.0


async def process_feed(
    xml_data: bytes,
    source_name: str = "",
    *,
    session: Optional[AsyncSession] = None,
    now: Optional[datetime] = None,
    vip_delivery: Optional[VipDelivery] = None,
    max_deals: Optional[int] = None,
) -> list[tuple[Product, float]]:
    offers = parse_feed(xml_data, source_name)
    remaining = max_deals if max_deals is not None else settings.MAX_DEALS_PER_RUN

    # Ліміт угод за прохід відрізає «хвіст» списку, тому спочатку йдуть
    # найглибші знижки: чим менше price від бази, тим вищий пріоритет.
    # Усі offer все одно обробляються — сортування впливає лише на пріоритет.
    offers.sort(key=_discount_ratio)

    if session is not None:
        deals = []
        for offer in offers:
            notify = remaining is None or remaining > 0
            deal = await process_offer(
                session,
                offer,
                now=now,
                vip_delivery=vip_delivery,
                notify=notify,
            )
            if deal is not None:
                deals.append(deal)
                if remaining is not None:
                    remaining -= 1
        return deals

    async with async_session() as owned_session:
        return await process_feed(
            xml_data,
            source_name,
            session=owned_session,
            now=now,
            vip_delivery=vip_delivery,
            max_deals=max_deals,
        )


async def process_feeds(
    urls: Iterable[str],
    *,
    timeout: float = 30.0,
    vip_delivery: Optional[VipDelivery] = None,
    now: Optional[datetime] = None,
    max_deals: Optional[int] = None,
) -> list[tuple[str, list[tuple[Product, float]]]]:
    results: list[tuple[str, list[tuple[Product, float]]]] = []
    remaining = max_deals if max_deals is not None else settings.MAX_DEALS_PER_RUN
    async with httpx.AsyncClient(
        follow_redirects=True,
        timeout=httpx.Timeout(timeout),
    ) as client:
        async with async_session() as session:
            for url in urls:
                try:
                    xml_data = await fetch_feed(url, timeout=timeout, client=client)
                    cap = None if remaining is None else max(0, remaining)
                    deals = await process_feed(
                        xml_data,
                        url,
                        session=session,
                        now=now,
                        vip_delivery=vip_delivery,
                        max_deals=cap,
                    )
                    if remaining is not None:
                        remaining -= len(deals)
                    results.append((url, deals))
                except (FeedParseError, asyncio.TimeoutError) as exc:
                    logger.error("Feed processing failed for {}: {}", url, exc)
    return results
