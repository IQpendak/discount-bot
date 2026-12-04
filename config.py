from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parent / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    BOT_TOKEN: str = ""
    CHANNEL_ID: int = 0
    ADMIN_ID: int = 0
    DATABASE_URL: str = "sqlite+aiosqlite:///./discount_bot.db"
    FEED_URLS: str = ""
    CHANNEL_LINK: str = "https://t.me/"

    # Таймаут завантаження одного фіду (великі YML бувають по 40+ МБ)
    FEED_TIMEOUT: float = 120.0
    # Обмеження на кількість знайдених угод за один прохід парсингу
    MAX_DEALS_PER_RUN: int = 20
    # Обмеження на кількість постів у канал за один прохід публікації
    MAX_CHANNEL_POSTS_PER_RUN: int = 5
    # Пост, який не встиг вийти й застарів, не публікується
    MAX_POST_AGE_HOURS: int = 24

    @property
    def feed_urls(self) -> List[str]:
        return [url.strip() for url in self.FEED_URLS.split(",") if url.strip()]


settings = Settings()
