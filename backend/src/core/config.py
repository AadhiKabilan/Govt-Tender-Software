import os
from pathlib import Path
from typing import Any

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BASE_DIR / "data"


class Settings(BaseSettings):
    # App
    app_name: str = "GTIS"
    app_version: str = "2.0.0"
    environment: str = "local"
    debug: bool = True
    api_v1_prefix: str = "/api"

    # Database
    database_url: str = f"sqlite:///{BASE_DIR / 'gtis.db'}"

    # Vector store
    vector_db_path: str = str(DATA_DIR / "chroma")
    embedding_model: str = "all-MiniLM-L6-v2"

    # Ollama AI
    ollama_base_url: str = "http://localhost:11434"
    ollama_active_model: str = "llama3.2"
    ollama_timeout: int = 90

    # File storage
    upload_dir: str = str(BASE_DIR / "uploads")
    documents_dir: str = str(BASE_DIR / "documents")
    exports_dir: str = str(BASE_DIR / "exports")

    # Scraper
    scraper_timeout: int = 30
    scraper_retry_count: int = 3
    scraper_retry_delay: float = 2.0
    scraper_rate_limit_delay: float = 1.5

    # Scheduler
    scheduler_enabled: bool = True
    scheduler_daily_hour: int = 8
    scheduler_daily_minute: int = 0

    # Notifications
    notification_desktop_enabled: bool = True
    notification_email_enabled: bool = False
    notification_email_smtp_host: str = ""
    notification_email_smtp_port: int = 587
    notification_email_username: str = ""
    notification_email_password: str = ""
    notification_email_from: str = ""
    notification_email_to: str = ""
    notification_telegram_enabled: bool = False
    notification_telegram_bot_token: str = ""
    notification_telegram_chat_id: str = ""

    model_config = SettingsConfigDict(
        env_file=BASE_DIR.parent / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    def get(self, key: str, default: Any = None) -> Any:
        return getattr(self, key, default)


settings = Settings()
