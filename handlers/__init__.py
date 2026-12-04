from aiogram import Dispatcher

from .admin import router as admin_router
from .payment import router as payment_router
from .user import router as user_router


def register_handlers(dispatcher: Dispatcher) -> None:
    dispatcher.include_router(user_router)
    dispatcher.include_router(payment_router)
    dispatcher.include_router(admin_router)


__all__ = ["register_handlers"]
