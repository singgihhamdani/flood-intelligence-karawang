"""Integration tests for PostgreSQL, PostGIS, and Alembic upgrade/downgrade cycle."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

from app.core.database import check_database_readiness

API_DIR = Path(__file__).resolve().parents[2]


def _get_test_db_urls() -> tuple[str, str]:
    app_url = os.environ.get("TEST_DATABASE_URL")
    migrator_url = os.environ.get("TEST_DATABASE_MIGRATOR_URL")
    if not app_url or not migrator_url:
        pytest.skip(
            "TEST_DATABASE_URL and TEST_DATABASE_MIGRATOR_URL must be set for DB integration tests"
        )
    return app_url, migrator_url


@pytest.mark.integration
def test_postgis_readiness_on_live_db() -> None:
    app_url, _ = _get_test_db_urls()
    engine = create_engine(app_url, future=True)
    try:
        health = check_database_readiness(engine)
        assert health.status == "ok"
        assert "POSTGIS" in health.postgis_version.upper()
        assert set(health.extensions) == {"postgis", "citext", "pg_trgm"}
        assert health.missing_extensions == []
    finally:
        engine.dispose()


@pytest.mark.integration
def test_alembic_upgrade_downgrade_upgrade_cycle(monkeypatch: pytest.MonkeyPatch) -> None:
    _, migrator_url = _get_test_db_urls()
    monkeypatch.setenv("DATABASE_MIGRATOR_URL", migrator_url)

    alembic_cfg = Config(str(API_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(API_DIR / "migrations"))

    command.upgrade(alembic_cfg, "head")

    engine = create_engine(migrator_url, future=True)
    try:
        with engine.connect() as conn:
            fn_exists = int(
                conn.execute(
                    text(
                        "SELECT COUNT(*) FROM pg_proc p "
                        "JOIN pg_namespace n ON n.oid = p.pronamespace "
                        "WHERE n.nspname = 'public' AND p.proname = 'set_updated_at'"
                    )
                ).scalar_one()
            )
            assert fn_exists == 1

        command.downgrade(alembic_cfg, "base")

        with engine.connect() as conn:
            fn_after_down = int(
                conn.execute(
                    text(
                        "SELECT COUNT(*) FROM pg_proc p "
                        "JOIN pg_namespace n ON n.oid = p.pronamespace "
                        "WHERE n.nspname = 'public' AND p.proname = 'set_updated_at'"
                    )
                ).scalar_one()
            )
            assert fn_after_down == 0

        command.upgrade(alembic_cfg, "head")

        with engine.connect() as conn:
            fn_after_reup = int(
                conn.execute(
                    text(
                        "SELECT COUNT(*) FROM pg_proc p "
                        "JOIN pg_namespace n ON n.oid = p.pronamespace "
                        "WHERE n.nspname = 'public' AND p.proname = 'set_updated_at'"
                    )
                ).scalar_one()
            )
            assert fn_after_reup == 1
    finally:
        engine.dispose()
