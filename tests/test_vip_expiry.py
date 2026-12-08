import unittest
from datetime import datetime, timedelta, timezone

from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from database.crud import get_vips_expiring
from database.database import _add_missing_columns
from database.models import Base, User


class VipExpiryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        async with self.engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        self.session_factory = async_sessionmaker(self.engine, expire_on_commit=False)

    async def asyncTearDown(self) -> None:
        await self.engine.dispose()

    async def test_only_unnotified_vips_expiring_within_24_hours_are_selected(
        self,
    ) -> None:
        now = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)
        expires_soon = now + timedelta(hours=12)
        async with self.session_factory() as session:
            session.add_all(
                [
                    User(user_id=1, vip_until=expires_soon),
                    User(user_id=2, vip_until=now - timedelta(minutes=1)),
                    User(user_id=3, vip_until=now + timedelta(days=2)),
                    User(
                        user_id=4,
                        vip_until=expires_soon,
                        vip_expiry_notified_for=expires_soon,
                    ),
                    User(
                        user_id=5,
                        vip_until=expires_soon,
                        vip_expiry_notified_for=now + timedelta(days=30),
                    ),
                    User(user_id=6),
                ]
            )
            await session.commit()

            users = await get_vips_expiring(
                session,
                now,
                now + timedelta(hours=24),
            )

        self.assertEqual([user.user_id for user in users], [1, 5])

    async def test_migration_adds_expiry_notice_column_to_existing_users(self) -> None:
        engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        async with engine.begin() as connection:
            await connection.exec_driver_sql(
                "CREATE TABLE users ("
                "user_id INTEGER PRIMARY KEY, username TEXT, "
                "vip_until DATETIME, created_at DATETIME NOT NULL)"
            )
            await connection.run_sync(_add_missing_columns)
            columns = await connection.run_sync(
                lambda sync_connection: {
                    column["name"]
                    for column in inspect(sync_connection).get_columns("users")
                }
            )
        await engine.dispose()

        self.assertIn("vip_expiry_notified_for", columns)


if __name__ == "__main__":
    unittest.main()
