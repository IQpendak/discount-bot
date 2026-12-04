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

    @property
    def feed_urls(self) -> List[str]:
        return [url.strip() for url in self.FEED_URLS.split(",") if url.strip()]


settings = Settings()
