"""Fail-fast settings for the allowlisted TiTiler service."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class TilerSettings(BaseSettings):
    """Runtime settings for the custom TiTiler raster service."""

    model_config = SettingsConfigDict(
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "Flood Intelligence Platform Tiler"
    app_version: str = "0.1.0"
    app_env: Literal["local", "staging", "production"] = "local"

    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_format: Literal["json", "console"] = "json"

    tiler_database_url: str = Field(..., min_length=1)
    storage_backend: Literal["filesystem", "s3"] = "filesystem"
    storage_local_root: Path = Path("/data/storage")

    @field_validator("tiler_database_url")
    @classmethod
    def validate_database_url(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed.startswith(("postgresql://", "postgresql+psycopg://")):
            raise ValueError(
                "TILER_DATABASE_URL must use a PostgreSQL scheme "
                "(postgresql:// or postgresql+psycopg://)"
            )
        return trimmed


@lru_cache(maxsize=1)
def get_tiler_settings() -> TilerSettings:
    """Return cached tiler settings loaded from environment variables."""
    return TilerSettings()
