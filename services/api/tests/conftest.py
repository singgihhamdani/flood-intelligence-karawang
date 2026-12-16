"""Shared pytest fixtures for backend unit and API tests."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from app.core.config import Settings
from app.core.region_config import RegionConfig, load_region_config
from app.storage.filesystem import FilesystemStorageBackend

REPO_ROOT = Path(__file__).resolve().parents[3]
REGION_CONFIG_DIR = REPO_ROOT / "config" / "regions"


@pytest.fixture()
def tmp_storage(tmp_path: Path) -> FilesystemStorageBackend:
    storage_root = tmp_path / "storage"
    storage_root.mkdir(parents=True, exist_ok=True)
    return FilesystemStorageBackend(storage_root)


@pytest.fixture()
def sample_settings(tmp_path: Path) -> Settings:
    storage_root = tmp_path / "storage"
    storage_root.mkdir(parents=True, exist_ok=True)
    return Settings(
        app_env="local",
        log_level="INFO",
        log_format="json",
        default_region_code="karawang",
        region_config_dir=REGION_CONFIG_DIR,
        database_url="postgresql+psycopg://fip_app:test@127.0.0.1:5432/fip_test",
        storage_backend="filesystem",
        storage_local_root=storage_root,
        allow_demo_data=False,
        session_cookie_secure=False,
    )


@pytest.fixture()
def karawang_region() -> RegionConfig:
    return load_region_config(REGION_CONFIG_DIR, "karawang")


@pytest.fixture()
def dummy_engine() -> MagicMock:
    return MagicMock()
