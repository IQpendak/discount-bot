from datetime import datetime, timedelta, timezone

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message
from loguru import logger

from config import settings
from database.database import async_session
from database.crud import (
    get_active_vips,
    get_delayed_posts,
    get_products,
    get_user,
    get_users,
    create_user,
    update_user,
)
from parser import process_feeds


router = Router(name="admin")


def is_admin(message: Message) -> bool:
    return message.from_user.id == settings.ADMIN_ID


@router.message(Command("stats"))
async def stats(message: Message) -> None:
    if not is_admin(message):
        await message.answer("⛔ Доступ заборонено.")
        return

    now = datetime.now(timezone.utc)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

    async with async_session() as session:
        users = await get_users(session)
        active_vips = await get_active_vips(session, now)
        products = await get_products(session)
        delayed_posts = await get_delayed_posts(session)

    discounted_today = 0
    for post in delayed_posts:
        approximate_created_at = post.publish_at
        if approximate_created_at.tzinfo is None:
            approximate_created_at = approximate_created_at.replace(tzinfo=timezone.utc)
        approximate_created_at -= timedelta(minutes=30)
        if approximate_created_at >= today_start:
            discounted_today += 1

    await message.answer(
        "📊 Статистика:\n"
        f"Користувачів: {len(users)}\n"
        f"Активних VIP: {len(active_vips)}\n"
        f"Товарів: {len(products)}\n"
        f"Знижок сьогодні: {discounted_today}"
    )


@router.message(Command("test_parse"))
async def test_parse(message: Message) -> None:
    if not is_admin(message):
        await message.answer("⛔ Доступ заборонено.")
        return

    if not settings.feed_urls:
        await message.answer("У FEED_URLS не налаштовано жодної адреси.")
        return

    await message.answer("Запускаю примусовий парсинг...")
    try:
        results = await process_feeds(
            settings.feed_urls,
            timeout=settings.FEED_TIMEOUT,
        )
    except Exception as exc:
        logger.exception("Admin test parse failed")
        await message.answer(f"Помилка парсингу: {exc}")
        return

    deal_count = sum(len(deals) for _, deals in results)
    await message.answer(
        f"Парсинг завершено. Оброблено фідів: {len(results)}. Знайдено знижок: {deal_count}."
    )


@router.message(Command("give_vip"))
async def give_vip(message: Message) -> None:
    if not is_admin(message):
        await message.answer("⛔ Доступ заборонено.")
        return

    parts = (message.text or "").split()
    if len(parts) != 3:
        await message.answer("Формат: /give_vip <user_id> <days>")
        return

    try:
        user_id = int(parts[1])
        days = int(parts[2])
        if days <= 0:
            raise ValueError
    except ValueError:
        await message.answer("user_id і days мають бути додатними цілими числами.")
        return

    now = datetime.now(timezone.utc)
    async with async_session() as session:
        user = await get_user(session, user_id)
        if user is None:
            user = await create_user(session, user_id)

        vip_until = user.vip_until
        if vip_until is not None and vip_until.tzinfo is None:
            vip_until = vip_until.replace(tzinfo=timezone.utc)
        if vip_until is not None and vip_until > now:
            vip_until += timedelta(days=days)
        else:
            vip_until = now + timedelta(days=days)

        await update_user(
            session,
            user_id,
            vip_until=vip_until,
        )

    await message.answer(
        f"VIP для {user_id} продовжено до {vip_until.strftime('%d.%m.%Y %H:%M')} UTC."
    )
