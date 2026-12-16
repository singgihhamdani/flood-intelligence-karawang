"""API tests for health, readiness, OpenAPI, and RFC 9457 error handling."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from fastapi import Query
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.database import DatabaseHealth
from app.core.errors import PROBLEM_MEDIA_TYPE, AppError
from app.core.region_config import RegionConfig
from app.main import create_app
from app.storage.filesystem import FilesystemStorageBackend


def test_liveness_returns_ok_and_request_id(
    sample_settings: Settings,
    dummy_engine: MagicMock,
    tmp_storage: FilesystemStorageBackend,
    karawang_region: RegionConfig,
) -> None:
    app = create_app(
        settings=sample_settings,
        db_engine=dummy_engine,
        storage=tmp_storage,
        region_config=karawang_region,
    )
    with TestClient(app) as client:
        response = client.get("/api/v1/health", headers={"X-Request-ID": "req-test-123"})

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "req-test-123"
    assert response.json() == {
        "data": {
            "status": "ok",
            "service": "api",
            "version": sample_settings.app_version,
            "env": "local",
            "region_code": "karawang",
        }
    }


def test_readiness_returns_ready_when_all_checks_pass(
    monkeypatch: pytest.MonkeyPatch,
    sample_settings: Settings,
    dummy_engine: MagicMock,
    tmp_storage: FilesystemStorageBackend,
    karawang_region: RegionConfig,
) -> None:
    monkeypatch.setattr(
        "app.api.v1.health.check_database_readiness",
        lambda _engine: DatabaseHealth(
            status="ok",
            postgres_version="PostgreSQL 17.2",
            postgis_version="POSTGIS=3.5.1",
            extensions=["citext", "pg_trgm", "postgis"],
            missing_extensions=[],
        ),
    )

    app = create_app(
        settings=sample_settings,
        db_engine=dummy_engine,
        storage=tmp_storage,
        region_config=karawang_region,
    )
    with TestClient(app) as client:
        response = client.get("/api/v1/health/ready")

    assert response.status_code == 200
    body = response.json()
    assert body["data"]["status"] == "ready"
    assert body["data"]["checks"]["database"]["status"] == "ok"
    assert body["data"]["checks"]["storage"]["status"] == "ok"
    assert body["data"]["checks"]["region"]["metric_epsg"] == 32748


def test_readiness_returns_rfc9457_503_when_db_fails(
    monkeypatch: pytest.MonkeyPatch,
    sample_settings: Settings,
    dummy_engine: MagicMock,
    tmp_storage: FilesystemStorageBackend,
    karawang_region: RegionConfig,
) -> None:
    def _boom(_engine: object) -> DatabaseHealth:
        raise RuntimeError("connection refused")

    monkeypatch.setattr("app.api.v1.health.check_database_readiness", _boom)

    app = create_app(
        settings=sample_settings,
        db_engine=dummy_engine,
        storage=tmp_storage,
        region_config=karawang_region,
    )
    with TestClient(app) as client:
        response = client.get("/api/v1/health/ready")

    assert response.status_code == 503
    assert response.headers["content-type"].startswith(PROBLEM_MEDIA_TYPE)
    body = response.json()
    assert body["status"] == 503
    assert body["title"] == "Service Unavailable"
    assert body["instance"] == "/api/v1/health/ready"
    assert body["request_id"]
    assert body["checks"]["database"]["status"] == "error"


def test_rfc9457_404_and_validation_and_app_error(
    sample_settings: Settings,
    dummy_engine: MagicMock,
    tmp_storage: FilesystemStorageBackend,
    karawang_region: RegionConfig,
) -> None:
    app = create_app(
        settings=sample_settings,
        db_engine=dummy_engine,
        storage=tmp_storage,
        region_config=karawang_region,
    )

    @app.get("/api/v1/_test/validate")
    def _validate(limit: int = Query(..., ge=1, le=500)) -> dict[str, int]:
        return {"limit": limit}

    @app.get("/api/v1/_test/domain-error")
    def _domain_error() -> None:
        raise AppError(
            status_code=409,
            title="Conflict",
            detail="Duplicate resource.",
            error_code="duplicate-resource",
        )

    @app.get("/api/v1/_test/crash")
    def _crash() -> None:
        raise RuntimeError("sensitive internal detail")

    with TestClient(app, raise_server_exceptions=False) as client:
        not_found = client.get("/api/v1/does-not-exist")
        assert not_found.status_code == 404
        assert not_found.headers["content-type"].startswith(PROBLEM_MEDIA_TYPE)
        assert not_found.json()["title"] == "Not Found"

        validation = client.get("/api/v1/_test/validate?limit=9999")
        assert validation.status_code == 422
        assert validation.headers["content-type"].startswith(PROBLEM_MEDIA_TYPE)
        val_body = validation.json()
        assert val_body["title"] == "Validation Error"
        assert isinstance(val_body["errors"], list) and len(val_body["errors"]) == 1

        domain = client.get("/api/v1/_test/domain-error")
        assert domain.status_code == 409
        assert domain.headers["content-type"].startswith(PROBLEM_MEDIA_TYPE)
        assert domain.json()["type"].endswith("/duplicate-resource")

        crash = client.get("/api/v1/_test/crash")
        assert crash.status_code == 500
        assert crash.headers["content-type"].startswith(PROBLEM_MEDIA_TYPE)
        assert "sensitive internal detail" not in crash.text


def test_openapi_schema_exposed_in_local(
    sample_settings: Settings,
    dummy_engine: MagicMock,
    tmp_storage: FilesystemStorageBackend,
    karawang_region: RegionConfig,
) -> None:
    app = create_app(
        settings=sample_settings,
        db_engine=dummy_engine,
        storage=tmp_storage,
        region_config=karawang_region,
    )
    with TestClient(app) as client:
        response = client.get("/api/v1/openapi.json")

    assert response.status_code == 200
    schema = response.json()
    assert "/api/v1/health" in schema["paths"]
    assert "/api/v1/health/ready" in schema["paths"]
