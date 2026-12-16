"""Unit tests for fail-fast configuration and region config loading."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.core.region_config import load_region_config


def test_settings_fail_fast_when_required_env_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("DEFAULT_REGION_CODE", raising=False)
    with pytest.raises(ValidationError):
        Settings()


def test_settings_rejects_non_postgres_database_url() -> None:
    with pytest.raises(ValidationError, match="PostgreSQL scheme"):
        Settings(
            default_region_code="karawang",
            database_url="sqlite:///tmp.db",
        )


def test_settings_production_blocks_demo_data() -> None:
    with pytest.raises(ValidationError, match="ALLOW_DEMO_DATA"):
        Settings(
            app_env="production",
            default_region_code="karawang",
            database_url="postgresql+psycopg://fip_app:secret@db:5432/fip",
            allow_demo_data=True,
            session_cookie_secure=True,
        )


def test_settings_production_requires_secure_session_cookie() -> None:
    with pytest.raises(ValidationError, match="SESSION_COOKIE_SECURE"):
        Settings(
            app_env="production",
            default_region_code="karawang",
            database_url="postgresql+psycopg://fip_app:secret@db:5432/fip",
            allow_demo_data=False,
            session_cookie_secure=False,
        )


def test_settings_parses_cors_origins(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "http://127.0.0.1:3000, http://localhost:3000")
    settings = Settings(
        default_region_code="karawang",
        database_url="postgresql+psycopg://fip_app:secret@db:5432/fip",
    )
    assert settings.cors_allowed_origins == [
        "http://127.0.0.1:3000",
        "http://localhost:3000",
    ]


def test_settings_empty_cors_origins_yields_empty_list(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "")
    settings = Settings(
        default_region_code="karawang",
        database_url="postgresql+psycopg://fip_app:secret@db:5432/fip",
    )
    assert settings.cors_allowed_origins == []


def test_load_karawang_region_config() -> None:
    repo_root = Path(__file__).resolve().parents[4]
    region = load_region_config(repo_root / "config" / "regions", "karawang")
    assert region.code == "karawang"
    assert region.metric_epsg == 32748
    assert region.timezone == "Asia/Jakarta"
    assert region.default_view.is_approximate is True


def test_load_region_config_missing_file_fails_fast(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_region_config(tmp_path, "unknown_region")
