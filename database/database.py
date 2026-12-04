from contextlib import asynccontextmanager
from collections.abc import AsyncIterator
from typing import Optional

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from .models import Base


engine: Optional[AsyncEngine] = None
session_factory: Optional[async_sessionmaker[AsyncSession]] = None


def configure_database(database_url: str) -> None:
    global engine, session_factory

    engine = create_async_engine(database_url, echo=False)
    session_factory = async_sessionmaker(
        engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )


async def init_database(database_url: str) -> None:
    configure_database(database_url)
    if engine is None:
        raise RuntimeError("Database engine is not configured")

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)


@asynccontextmanager
async def async_session() -> AsyncIterator[AsyncSession]:
    if session_factory is None:
        raise RuntimeError(
            "Database is not configured. Call configure_database() or init_database() first."
        )

    async with session_factory() as session:
        yield session
