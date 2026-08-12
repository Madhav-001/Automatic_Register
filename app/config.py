"""Application configuration loaded from environment / .env file."""
from __future__ import annotations

import hashlib
import os
from functools import lru_cache
from pathlib import Path
from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Server
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    app_name: str = "Event Check-In System"
    debug: bool = False

    # Database
    database_path: str = "data/event.db"

    # Normalization
    default_country_code: str = "91"

    # Admin authentication
    admin_password: str = "change-me"
    secret_key: str = "CHANGE-THIS-SECRET-KEY-IN-PRODUCTION"
    session_expire_hours: int = 8

    # ID / Tag assignment
    id_card_prefix: str = "A-"
    tag_prefix: str = "T-"

    # Google Sheets
    google_service_account_file: str = "secrets/google-service-account.json"
    google_sheet_id: str = ""
    google_sheet_name: str = ""

    # Sync
    sync_interval_minutes: int = 0  # 0 = manual only

    # Sound
    success_sound: bool = True
    error_sound: bool = True

    # Auto-return delay (ms) after verification
    result_display_ms: int = 4000

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.database_path}"

    @property
    def admin_password_hash(self) -> str:
        """SHA-256 hash of admin password (for comparison)."""
        return hashlib.sha256(self.admin_password.encode()).hexdigest()

    @property
    def db_path(self) -> Path:
        p = Path(self.database_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        return p


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
