from datetime import datetime, timedelta, timezone
from typing import Optional, Sequence

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from .models import DelayedPost, Payment, PriceHistory, Product, User, utc_now


# Users
async def create_user(
    session: AsyncSession,
    user_id: int,
    username: Optional[str] = None,
    vip_until: Optional[datetime] = None,
) -> User:
    user = User(user_id=user_id, username=username, vip_until=vip_until)
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user


async def get_user(session: AsyncSession, user_id: int) -> Optional[User]:
    return await session.get(User, user_id)


async def get_users(session: AsyncSession) -> Sequence[User]:
    result = await session.execute(select(User).order_by(User.user_id))
    return result.scalars().all()


async def get_active_vips(
    session: AsyncSession, now: datetime
) -> Sequence[User]:
    result = await session.execute(
        select(User)
        .where(User.vip_until.is_not(None), User.vip_until > now)
        .order_by(User.user_id)
    )
    return result.scalars().all()


async def get_vips_expiring(
    session: AsyncSession, now: datetime, deadline: datetime
) -> Sequence[User]:
    result = await session.execute(
        select(User)
        .where(
            User.vip_until > now,
            User.vip_until <= deadline,
            (
                User.vip_expiry_notified_for.is_(None)
                | (User.vip_expiry_notified_for != User.vip_until)
            ),
        )
        .order_by(User.vip_until, User.user_id)
    )
    return result.scalars().all()


async def update_user(
    session: AsyncSession,
    user_id: int,
    *,
    username: Optional[str] = None,
    vip_until: Optional[datetime] = None,
    vip_expiry_notified_for: Optional[datetime] = None,
) -> Optional[User]:
    user = await session.get(User, user_id)
    if user is None:
        return None

    if username is not None:
        user.username = username
    if vip_until is not None:
        user.vip_until = vip_until
    if vip_expiry_notified_for is not None:
        user.vip_expiry_notified_for = vip_expiry_notified_for

    await session.commit()
    await session.refresh(user)
    return user


async def delete_user(session: AsyncSession, user_id: int) -> bool:
    user = await session.get(User, user_id)
    if user is None:
        return False
    await session.delete(user)
    await session.commit()
    return True


# Products
async def create_product(
    session: AsyncSession,
    *,
    external_id: str,
    shop_name: str,
    title: str,
    category: str,
    url: str,
    current_price: float,
    in_stock: bool = True,
    image_url: Optional[str] = None,
    last_notified_at: Optional[datetime] = None,
    commit: bool = True,
) -> Product:
    product = Product(
        external_id=external_id,
        shop_name=shop_name,
        title=title,
        category=category,
        url=url,
        current_price=current_price,
        in_stock=in_stock,
        image_url=image_url,
        last_notified_at=last_notified_at,
    )
    session.add(product)
    if commit:
        await session.commit()
        await session.refresh(product)
    else:
        # Батч-режим: id доступний після flush, fsync на кожен рядок не робимо
        await session.flush()
    return product


async def get_product(session: AsyncSession, product_id: int) -> Optional[Product]:
    return await session.get(Product, product_id)


async def get_product_by_external_id(
    session: AsyncSession, external_id: str
) -> Optional[Product]:
    result = await session.execute(
        select(Product).where(Product.external_id == external_id)
    )
    return result.scalar_one_or_none()


async def get_products(session: AsyncSession) -> Sequence[Product]:
    result = await session.execute(select(Product).order_by(Product.id))
    return result.scalars().all()


async def update_product(
    session: AsyncSession,
    product_id: int,
    **values,
) -> Optional[Product]:
    product = await session.get(Product, product_id)
    if product is None:
        return None

    allowed_fields = {
        "external_id",
        "shop_name",
        "title",
        "category",
        "url",
        "image_url",
        "current_price",
        "in_stock",
        "last_notified_at",
    }
    for field, value in values.items():
        if field in allowed_fields:
            setattr(product, field, value)

    await session.commit()
    await session.refresh(product)
    return product


async def update_product_price(
    session: AsyncSession,
    product_id: int,
    *,
    current_price: float,
    in_stock: bool,
    title: Optional[str] = None,
    url: Optional[str] = None,
    image_url: Optional[str] = None,
    last_notified_at: Optional[datetime] = None,
    commit: bool = True,
) -> Optional[Product]:
    product = await session.get(Product, product_id)
    if product is None:
        return None

    product.current_price = current_price
    product.in_stock = in_stock
    if title is not None:
        product.title = title
    if url is not None:
        product.url = url
    if image_url is not None:
        product.image_url = image_url
    if last_notified_at is not None:
        product.last_notified_at = last_notified_at

    if commit:
        await session.commit()
        await session.refresh(product)
    else:
        await session.flush()
    return product


async def delete_product(session: AsyncSession, product_id: int) -> bool:
    product = await session.get(Product, product_id)
    if product is None:
        return False
    await session.delete(product)
    await session.commit()
    return True


# Price history
async def create_price_history(
    session: AsyncSession,
    *,
    product_id: int,
    price: float,
    recorded_at: Optional[datetime] = None,
    commit: bool = True,
) -> PriceHistory:
    history = PriceHistory(
        product_id=product_id,
        price=price,
        recorded_at=recorded_at if recorded_at is not None else utc_now(),
    )
    session.add(history)
    if commit:
        await session.commit()
        await session.refresh(history)
    else:
        await session.flush()
    return history


async def get_price_history(
    session: AsyncSession,
    product_id: int,
    *,
    since: Optional[datetime] = None,
) -> Sequence[PriceHistory]:
    statement = (
        select(PriceHistory)
        .where(PriceHistory.product_id == product_id)
        .order_by(PriceHistory.recorded_at.desc())
    )
    if since is not None:
        statement = statement.where(PriceHistory.recorded_at >= since)
    result = await session.execute(statement)
    return result.scalars().all()


async def update_price_history(
    session: AsyncSession,
    history_id: int,
    *,
    price: Optional[float] = None,
    recorded_at: Optional[datetime] = None,
) -> Optional[PriceHistory]:
    history = await session.get(PriceHistory, history_id)
    if history is None:
        return None
    if price is not None:
        history.price = price
    if recorded_at is not None:
        history.recorded_at = recorded_at
    await session.commit()
    await session.refresh(history)
    return history


async def delete_price_history(
    session: AsyncSession, history_id: int
) -> bool:
    history = await session.get(PriceHistory, history_id)
    if history is None:
        return False
    await session.delete(history)
    await session.commit()
    return True


# Delayed posts
async def create_delayed_post(
    session: AsyncSession,
    *,
    product_id: int,
    message_text: str,
    affiliate_url: str,
    publish_at: datetime,
    image_url: Optional[str] = None,
    is_published: bool = False,
    commit: bool = True,
) -> DelayedPost:
    post = DelayedPost(
        product_id=product_id,
        message_text=message_text,
        affiliate_url=affiliate_url,
        publish_at=publish_at,
        image_url=image_url,
        is_published=is_published,
    )
    session.add(post)
    if commit:
        await session.commit()
        await session.refresh(post)
    else:
        await session.flush()
    return post


async def get_delayed_post(
    session: AsyncSession, post_id: int
) -> Optional[DelayedPost]:
    return await session.get(DelayedPost, post_id)


async def get_delayed_posts(session: AsyncSession) -> Sequence[DelayedPost]:
    result = await session.execute(
        select(DelayedPost).order_by(DelayedPost.publish_at.desc())
    )
    return result.scalars().all()


async def get_delayed_posts_due(
    session: AsyncSession, now: datetime
) -> Sequence[DelayedPost]:
    result = await session.execute(
        select(DelayedPost)
        .where(
            DelayedPost.is_published.is_(False),
            DelayedPost.publish_at <= now,
        )
        .order_by(DelayedPost.publish_at)
    )
    return result.scalars().all()


async def update_delayed_post(
    session: AsyncSession,
    post_id: int,
    **values,
) -> Optional[DelayedPost]:
    post = await session.get(DelayedPost, post_id)
    if post is None:
        return None

    allowed_fields = {
        "product_id",
        "message_text",
        "image_url",
        "affiliate_url",
        "publish_at",
        "is_published",
    }
    for field, value in values.items():
        if field in allowed_fields:
            setattr(post, field, value)

    await session.commit()
    await session.refresh(post)
    return post


async def mark_delayed_post_published(
    session: AsyncSession, post_id: int
) -> Optional[DelayedPost]:
    post = await session.get(DelayedPost, post_id)
    if post is None:
        return None
    post.is_published = True
    await session.commit()
    await session.refresh(post)
    return post


async def delete_delayed_post(session: AsyncSession, post_id: int) -> bool:
    post = await session.get(DelayedPost, post_id)
    if post is None:
        return False
    await session.delete(post)
    await session.commit()
    return True


# Payments
async def create_payment(
    session: AsyncSession,
    *,
    user_id: int,
    amount_stars: int,
    telegram_payment_charge_id: str,
) -> Payment:
    payment = Payment(
        user_id=user_id,
        amount_stars=amount_stars,
        telegram_payment_charge_id=telegram_payment_charge_id,
    )
    session.add(payment)
    await session.commit()
    await session.refresh(payment)
    return payment


async def activate_vip_from_payment(
    session: AsyncSession,
    *,
    user_id: int,
    username: Optional[str],
    amount_stars: int,
    telegram_payment_charge_id: str,
    now: datetime,
    vip_days: int = 30,
) -> tuple[Optional[datetime], bool]:
    """Atomically records a payment and activates or extends VIP access."""
    existing = await get_payment_by_charge_id(
        session,
        telegram_payment_charge_id,
    )
    if existing is not None:
        return None, True

    user = await session.get(User, user_id)
    if user is None:
        user = User(user_id=user_id, username=username)
        session.add(user)
        await session.flush()
    else:
        user.username = username

    vip_until = user.vip_until
    if vip_until is not None and vip_until.tzinfo is None:
        vip_until = vip_until.replace(tzinfo=timezone.utc)
    if vip_until is not None and vip_until > now:
        vip_until = vip_until + timedelta(days=vip_days)
    else:
        vip_until = now + timedelta(days=vip_days)

    user.vip_until = vip_until
    session.add(
        Payment(
            user_id=user_id,
            amount_stars=amount_stars,
            telegram_payment_charge_id=telegram_payment_charge_id,
        )
    )

    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        existing = await get_payment_by_charge_id(
            session,
            telegram_payment_charge_id,
        )
        if existing is not None:
            return None, True
        raise

    await session.refresh(user)
    return vip_until, False


async def get_payment(
    session: AsyncSession, payment_id: int
) -> Optional[Payment]:
    return await session.get(Payment, payment_id)


async def get_payment_by_charge_id(
    session: AsyncSession, charge_id: str
) -> Optional[Payment]:
    result = await session.execute(
        select(Payment).where(
            Payment.telegram_payment_charge_id == charge_id
        )
    )
    return result.scalar_one_or_none()


async def get_payments_by_user(
    session: AsyncSession, user_id: int
) -> Sequence[Payment]:
    result = await session.execute(
        select(Payment)
        .where(Payment.user_id == user_id)
        .order_by(Payment.created_at.desc())
    )
    return result.scalars().all()


async def update_payment(
    session: AsyncSession,
    payment_id: int,
    *,
    amount_stars: Optional[int] = None,
    telegram_payment_charge_id: Optional[str] = None,
) -> Optional[Payment]:
    payment = await session.get(Payment, payment_id)
    if payment is None:
        return None
    if amount_stars is not None:
        payment.amount_stars = amount_stars
    if telegram_payment_charge_id is not None:
        payment.telegram_payment_charge_id = telegram_payment_charge_id
    await session.commit()
    await session.refresh(payment)
    return payment


async def delete_payment(session: AsyncSession, payment_id: int) -> bool:
    payment = await session.get(Payment, payment_id)
    if payment is None:
        return False
    await session.delete(payment)
    await session.commit()
    return True
