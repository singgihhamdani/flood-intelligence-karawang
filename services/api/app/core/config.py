"""Fail-fast application settings validated via pydantic-settings."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration for the Flood Intelligence Platform API.

    Required environment variables must be present at startup; missing or invalid
    values cause immediate fail-fast termination (ARCHITECTURE.md §9.3).
    """

    model_config = SettingsConfigDict(
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "Flood Intelligence Platform API"
    app_version: str = "0.1.0"
    app_env: Literal["local", "staging", "production"] = "local"

    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_format: Literal["json", "console"] = "json"

    default_region_code: str = Field(..., min_length=1)
    region_config_dir: Path = Path("/config/regions")

    database_url: str = Field(..., min_length=1)
    database_migrator_url: str | None = None

    storage_backend: Literal["filesystem", "s3"] = "filesystem"
    storage_local_root: Path = Path("/data/storage")

    allow_demo_data: bool = False
    require_auth_for_internal_reads: bool = False
    session_ttl_hours: int = Field(default=12, ge=1, le=720)
    session_cookie_secure: bool = False

    cors_allowed_origins: Annotated[list[str], NoDecode] = Field(default_factory=list)

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed.startswith(("postgresql://", "postgresql+psycopg://")):
            raise ValueError(
                "DATABASE_URL must use a PostgreSQL scheme (postgresql:// or postgresql+psycopg://)"
            )
        return trimmed

    @field_validator("database_migrator_url")
    @classmethod
    def validate_migrator_url(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        trimmed = value.strip()
        if not trimmed.startswith(("postgresql://", "postgresql+psycopg://")):
            raise ValueError(
                "DATABASE_MIGRATOR_URL must use a PostgreSQL scheme "
                "(postgresql:// or postgresql+psycopg://)"
            )
        return trimmed

    @field_validator("cors_allowed_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: object) -> list[str]:
        if value is None or value == "":
            return []
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        if isinstance(value, list):
            return [str(origin).strip() for origin in value if str(origin).strip()]
        raise ValueError("CORS_ALLOWED_ORIGINS must be a comma-separated string or list of origins")

    @model_validator(mode="after")
    def validate_production_guards(self) -> Settings:
        if self.app_env == "production":
            if self.allow_demo_data:
                raise ValueError("ALLOW_DEMO_DATA must be false in production (ADR-010)")
            if not self.session_cookie_secure:
                raise ValueError("SESSION_COOKIE_SECURE must be true in production (ADR-004)")
            if not self.require_auth_for_internal_reads:
                raise ValueError(
                    "REQUIRE_AUTH_FOR_INTERNAL_READS must be true in production (ARCHITECTURE §6.4)"
                )
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings loaded from environment variables."""
    return Settings()
