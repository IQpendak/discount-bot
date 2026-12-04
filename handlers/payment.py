from datetime import datetime, timedelta, timezone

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
    create_payment,
    create_user,
    get_payment_by_charge_id,
    get_user,
    update_user,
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
        existing_payment = await get_payment_by_charge_id(session, charge_id)
        if existing_payment is not None:
            await message.answer(
                "Цей платіж уже був оброблений раніше.",
                reply_markup=main_menu(),
            )
            return

        user = await get_user(session, message.from_user.id)
        if user is None:
            user = await create_user(
                session,
                message.from_user.id,
                message.from_user.username,
            )

        vip_until = user.vip_until
        if vip_until is not None and vip_until.tzinfo is None:
            vip_until = vip_until.replace(tzinfo=timezone.utc)

        if vip_until is not None and vip_until > now:
            vip_until = vip_until + timedelta(days=30)
        else:
            vip_until = now + timedelta(days=30)

        await update_user(
            session,
            message.from_user.id,
            username=message.from_user.username,
            vip_until=vip_until,
        )

        await create_payment(
            session,
            user_id=message.from_user.id,
            amount_stars=150,
            telegram_payment_charge_id=charge_id,
        )

    await message.answer(
        f"✅ VIP активовано до {vip_until.strftime('%d.%m.%Y %H:%M')} UTC",
        reply_markup=main_menu(),
    )
