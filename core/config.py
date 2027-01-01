"""Configuration manager for UTDI Academic Assistant."""
import os
from pathlib import Path
from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "UTDI Academic Assistant"
    APP_ENV: str = "development"
    APP_DEBUG: bool = False
    DATABASE_URL: str = "sqlite:///./database/academic_assistant.db"
    APP_TIMEZONE: str = "Asia/Jakarta"
    DASHBOARD_SECRET_KEY: str = "change_this_to_a_strong_secret"
    PLAYWRIGHT_BROWSERS_PATH: Optional[str] = None
    CLAUDE_API_KEY: Optional[str] = None
    GEMINI_API_KEY: Optional[str] = None
    # auto | anthropic | gemini | local
    AI_PROVIDER: Optional[str] = None
    AI_MODEL: Optional[str] = None
    AI_TIMEOUT: float = 30.0

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )


def get_settings() -> Settings:
    return Settings()


settings = get_settings()


def get_project_root() -> Path:
    return Path(__file__).resolve().parent.parent


def get_database_path() -> Path:
    db_url = settings.DATABASE_URL
    if db_url.startswith("sqlite:///"):
        path = db_url.replace("sqlite:///", "")
        if not os.path.isabs(path):
            path = str(get_project_root() / path)
        return Path(path)
    return Path(db_url)
