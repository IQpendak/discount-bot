import asyncio
from datetime import datetime, timedelta, timezone

from aiogram import Bot, Dispatcher
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from loguru import logger

from config import settings
from database.database import async_session, init_database
from database.crud import (
    get_delayed_posts_due,
    get_vips_expiring,
    mark_delayed_post_published,
    update_user,
)
from handlers import register_handlers
from parser import FeedParseError, process_feeds


async def deliver_vip_deals(
    bot: Bot,
) :
    async def callback(users, message_text: str, offer) -> None:
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="🛒 Купити зі знижкою",
                        url=offer.url,
                    )
                ]
            ]
        )

        for index, user in enumerate(users):
            try:
                if offer.image_url:
                    try:
                        await bot.send_photo(
                            chat_id=user.user_id,
                            photo=offer.image_url,
                            caption=message_text,
                            parse_mode="HTML",
                            reply_markup=keyboard,
                        )
                    except Exception:
                        await bot.send_message(
                            chat_id=user.user_id,
                            text=message_text,
                            parse_mode="HTML",
                            reply_markup=keyboard,
                        )
                else:
                    await bot.send_message(
                        chat_id=user.user_id,
                        text=message_text,
                        parse_mode="HTML",
                        reply_markup=keyboard,
                    )
            except TelegramForbiddenError:
                logger.warning("User {} blocked the bot", user.user_id)
            except TelegramRetryAfter as exc:
                await asyncio.sleep(exc.retry_after)
            except Exception as exc:
                logger.exception(
                    "Failed to deliver VIP deal to {}: {}",
                    user.user_id,
                    exc,
                )

            if index < len(users) - 1:
                await asyncio.sleep(0.045)

    return callback


async def parse_feeds_job(bot: Bot) -> None:
    if not settings.feed_urls:
        logger.warning("FEED_URLS is empty; feed parsing skipped")
        return

    vip_delivery = await deliver_vip_deals(bot)
    try:
        results = await process_feeds(
            settings.feed_urls,
            timeout=settings.FEED_TIMEOUT,
            vip_delivery=vip_delivery,
        )
        deal_count = sum(len(deals) for _, deals in results)
        logger.info(
            "Parsed {} feeds; found {} deals",
            len(results),
            deal_count,
        )
    except FeedParseError as exc:
        logger.error("Feed parsing failed: {}", exc)
    except Exception as exc:
        logger.exception("Unexpected feed parsing error: {}", exc)


async def notify_expiring_vips_job(bot: Bot) -> None:
    now = datetime.now(timezone.utc)
    deadline = now + timedelta(hours=24)

    async with async_session() as session:
        expiring_vips = await get_vips_expiring(session, now, deadline)

    for user in expiring_vips:
        vip_until = user.vip_until
        if vip_until is None:
            continue
        if vip_until.tzinfo is None:
            vip_until = vip_until.replace(tzinfo=timezone.utc)
        try:
            await bot.send_message(
                chat_id=user.user_id,
                text=(
                    "⏳ Ваша VIP-підписка закінчується менш ніж за 24 години "
                    f"({vip_until.strftime('%d.%m.%Y %H:%M')} UTC). "
                    "Продовжіть її, щоб не втратити миттєві сповіщення:"
                ),
                reply_markup=InlineKeyboardMarkup(
                    inline_keyboard=[
                        [
                            InlineKeyboardButton(
                                text="💎 Продовжити VIP",
                                callback_data="buy_vip",
                            )
                        ]
                    ]
                ),
            )
        except Exception as exc:
            logger.warning(
                "Failed to notify VIP expiry for user {}: {}",
                user.user_id,
                exc,
            )
            continue

        async with async_session() as session:
            updated_user = await update_user(
                session,
                user.user_id,
                vip_expiry_notified_for=vip_until,
            )
        if updated_user is None:
            logger.warning(
                "VIP expiry notice sent but user {} no longer exists",
                user.user_id,
            )


async def publish_delayed_posts_job(bot: Bot) -> None:
    now = datetime.now(timezone.utc)
    async with async_session() as session:
        posts = await get_delayed_posts_due(session, now)
        cutoff = now - timedelta(hours=settings.MAX_POST_AGE_HOURS)
        published_count = 0

        for post in posts:
            publish_at = post.publish_at
            if publish_at.tzinfo is None:
                publish_at = publish_at.replace(tzinfo=timezone.utc)
            if publish_at < cutoff:
                await mark_delayed_post_published(session, post.id)
                logger.warning("Discarded stale delayed post {}", post.id)
                continue
            if published_count >= settings.MAX_CHANNEL_POSTS_PER_RUN:
                break

            keyboard = InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text="🛒 Купити зі знижкою",
                            url=post.affiliate_url,
                        )
                    ]
                ]
            )
            try:
                if post.image_url:
                    try:
                        await bot.send_photo(
                            chat_id=settings.CHANNEL_ID,
                            photo=post.image_url,
                            caption=post.message_text,
                            parse_mode="HTML",
                            reply_markup=keyboard,
                        )
                    except Exception:
                        await bot.send_message(
                            chat_id=settings.CHANNEL_ID,
                            text=post.message_text,
                            parse_mode="HTML",
                            reply_markup=keyboard,
                        )
                else:
                    await bot.send_message(
                        chat_id=settings.CHANNEL_ID,
                        text=post.message_text,
                        parse_mode="HTML",
                        reply_markup=keyboard,
                    )
                await mark_delayed_post_published(session, post.id)
                published_count += 1
                logger.info("Published delayed post {}", post.id)
            except Exception as exc:
                logger.exception(
                    "Failed to publish delayed post {}: {}",
                    post.id,
                    exc,
                )


async def main() -> None:
    if not settings.BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN is not configured")
    if not settings.CHANNEL_ID:
        raise RuntimeError("CHANNEL_ID is not configured")

    await init_database(settings.DATABASE_URL)

    bot = Bot(token=settings.BOT_TOKEN)
    dispatcher = Dispatcher()
    register_handlers(dispatcher)

    scheduler = AsyncIOScheduler(timezone="UTC")
    scheduler.add_job(
        parse_feeds_job,
        "interval",
        minutes=30,
        args=[bot],
        id="parse_feeds",
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        publish_delayed_posts_job,
        "interval",
        minutes=1,
        args=[bot],
        id="publish_delayed_posts",
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        notify_expiring_vips_job,
        "interval",
        minutes=15,
        args=[bot],
        id="notify_expiring_vips",
        max_instances=1,
        coalesce=True,
    )
    scheduler.start()

    logger.info("Bot started")
    await dispatcher.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
