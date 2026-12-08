from contextlib import asynccontextmanager
from collections.abc import AsyncIterator
from typing import Optional

from sqlalchemy import event, inspect, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from .models import Base


engine: Optional[AsyncEngine] = None
session_factory: Optional[async_sessionmaker[AsyncSession]] = None

# Існують у старих БД, тому створюються ідіоматично (CREATE INDEX IF NOT EXISTS),
# а не лише через create_all, який чіпає тільки нові таблиці.
EXTRA_INDEXES = (
    "CREATE INDEX IF NOT EXISTS ix_price_history_product_id "
    "ON price_history (product_id)",
    "CREATE INDEX IF NOT EXISTS ix_delayed_posts_publish_at "
    "ON delayed_posts (publish_at)",
)

# Колонки, яких немає в БД, створених ранішими версіями: create_all їх не додає.
MISSING_COLUMNS = {
    "users": (
        ("vip_expiry_notified_for", "DATETIME"),
    ),
}


def configure_database(database_url: str) -> None:
    global engine, session_factory

    engine = create_async_engine(database_url, echo=False)

    if database_url.startswith("sqlite"):
        # WAL + synchronous=NORMAL дають порядок прискорення при масових
        # вставках фіду (десятки тисяч рядків за прохід).
        @event.listens_for(engine.sync_engine, "connect")
        def _apply_sqlite_pragmas(dbapi_connection, _connection_record) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA busy_timeout=15000")
            cursor.close()

    session_factory = async_sessionmaker(
        engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )


def _add_missing_columns(sync_connection) -> None:
    """М'яка міграція: додати відсутні колонки в існуючих таблицях.

    create_all змінює лише нові таблиці, а продакшн-БД уже наповнена, тому
    нові поля додаємо через ALTER TABLE ADD COLUMN.
    """
    inspector = inspect(sync_connection)
    for table, columns in MISSING_COLUMNS.items():
        if not inspector.has_table(table):
            continue
        existing = {column["name"] for column in inspector.get_columns(table)}
        for name, sql_type in columns:
            if name in existing:
                continue
            sync_connection.execute(
                text(f"ALTER TABLE {table} ADD COLUMN {name} {sql_type}")
            )


async def init_database(database_url: str) -> None:
    configure_database(database_url)
    if engine is None:
        raise RuntimeError("Database engine is not configured")

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
        await connection.run_sync(_add_missing_columns)
        for statement in EXTRA_INDEXES:
            await connection.execute(text(statement))


@asynccontextmanager
async def async_session() -> AsyncIterator[AsyncSession]:
    if session_factory is None:
        raise RuntimeError(
            "Database is not configured. Call configure_database() or init_database() first."
        )

    async with session_factory() as session:
        yield session
