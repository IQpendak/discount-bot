from datetime import datetime, timezone
from typing import Optional

from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from database.database import async_session
from database.crud import create_user, get_user, update_user
from config import settings


router = Router(name="user")


def main_menu(user_id: Optional[int] = None) -> InlineKeyboardMarkup:
    buttons = [
        [
            InlineKeyboardButton(
                text="💎 Купити VIP (150 ⭐ / 30 днів)",
                callback_data="buy_vip",
            )
        ],
        [InlineKeyboardButton(text="👤 Перевірити мій VIP", callback_data="my_status")],
        [InlineKeyboardButton(text="📢 Наш канал зі знижками", callback_data="channel")],
    ]
    if user_id == settings.ADMIN_ID:
        buttons.append(
            [InlineKeyboardButton(text="🛠 Адмін-панель", callback_data="admin:home")]
        )
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def _welcome_text() -> str:
    return (
        "Вітаємо у боті моніторингу аномальних знижок!\n\n"
        "VIP-підписка дає миттєві повідомлення про реальні падіння цін "
        "та дозволяє отримувати аномальні пропозиції на 30 хвилин раніше "
        "за публікацію у відкритому каналі."
    )


@router.message(CommandStart())
async def start(message: Message) -> None:
    async with async_session() as session:
        user = await get_user(session, message.from_user.id)
        if user is None:
            await create_user(
                session,
                message.from_user.id,
                message.from_user.username,
            )
        else:
            await update_user(
                session,
                message.from_user.id,
                username=message.from_user.username,
            )

    await message.answer(
        _welcome_text(),
        reply_markup=main_menu(message.from_user.id),
    )


@router.callback_query(F.data == "my_status")
async def status_callback(callback: CallbackQuery) -> None:
    now = datetime.now(timezone.utc)
    async with async_session() as session:
        user = await get_user(session, callback.from_user.id)

    vip_until = user.vip_until if user is not None else None
    if vip_until is not None and vip_until.tzinfo is None:
        vip_until = vip_until.replace(tzinfo=timezone.utc)

    if vip_until is not None and vip_until > now:
        text = f"✅ VIP активний до {vip_until.strftime('%d.%m.%Y %H:%M')} UTC"
    else:
        text = "❌ VIP-підписка зараз не активна."

    await callback.answer()
    await callback.message.edit_text(
        text,
        reply_markup=main_menu(callback.from_user.id),
    )


@router.callback_query(F.data == "channel")
async def channel_callback(callback: CallbackQuery) -> None:
    await callback.answer()
    await callback.message.edit_text(
        "📢 Відкритий канал зі знижками:",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="Перейти до каналу",
                        url=settings.CHANNEL_LINK,
                    )
                ]
            ]
        ),
    )
