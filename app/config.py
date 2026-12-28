from __future__ import annotations

import os
from functools import lru_cache

from dotenv import load_dotenv
from pydantic import BaseModel, Field

load_dotenv()

PLACEHOLDER_BOT_TOKENS = {
    "",
    "your_telegram_bot_token_here",
    "put_your_telegram_bot_token_here",
    "changeme",
}


class Settings(BaseModel):
    app_name: str = Field(default_factory=lambda: os.getenv("APP_NAME", "EduFlow"))
    database_url: str = Field(
        default_factory=lambda: os.getenv("DATABASE_URL", "sqlite:///./eduflow.db")
    )
    bot_token: str = Field(default_factory=lambda: os.getenv("BOT_TOKEN", ""))
    env: str = Field(default_factory=lambda: os.getenv("ENV", "local"))
    currency_symbol: str = Field(default_factory=lambda: os.getenv("CURRENCY_SYMBOL", "$"))
    campus_name: str = Field(default_factory=lambda: os.getenv("CAMPUS_NAME", "Main Campus"))
    log_level: str = Field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO"))

    @property
    def bot_token_configured(self) -> bool:
        token = (self.bot_token or "").strip()
        return token not in PLACEHOLDER_BOT_TOKENS and ":" in token


@lru_cache
def get_settings() -> Settings:
    return Settings()
