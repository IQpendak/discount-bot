from datetime import datetime, timezone

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import (
    CallbackQuery,
    LabeledPrice,
    InlineKeyboardMarkup,
    PreCheckoutQuery,
)
from aiogram.types import SuccessfulPayment

from database.database import async_session
from database.crud import (
    activate_vip_from_payment,
)

from .user import main_menu


router = Router(name="payment")


@router.callback_query(F.data == "buy_vip")
async def buy_vip(callback: CallbackQuery) -> None:
    await callback.answer()
    await callback.message.answer_invoice(
        title="VIP-підписка на 30 днів",
        description="Миттєві аномальні знижки та пропозиції за 30 хвилин до каналу",
        currency="XTR",
        prices=[LabeledPrice(label="VIP-доступ на 30 днів", amount=150)],
        payload="vip_30_days",
        provider_token="",
    )


@router.pre_checkout_query()
async def pre_checkout(pre_checkout: PreCheckoutQuery) -> None:
    await pre_checkout.answer(
        ok=pre_checkout.invoice_payload == "vip_30_days",
        error_message="Невідома комбінація товару.",
    )


@router.message(F.successful_payment)
async def successful_payment(message) -> None:
    payment: SuccessfulPayment = message.successful_payment
    if payment.invoice_payload != "vip_30_days":
        return

    now = datetime.now(timezone.utc)
    charge_id = payment.telegram_payment_charge_id

    async with async_session() as session:
        vip_until, duplicate = await activate_vip_from_payment(
            session,
            user_id=message.from_user.id,
            username=message.from_user.username,
            amount_stars=150,
            telegram_payment_charge_id=charge_id,
            now=now,
        )
        if duplicate:
            await message.answer(
                "Цей платіж уже був оброблений раніше.",
                reply_markup=main_menu(message.from_user.id),
            )
            return

    await message.answer(
        f"✅ VIP активовано до {vip_until.strftime('%d.%m.%Y %H:%M')} UTC",
        reply_markup=main_menu(message.from_user.id),
    )
