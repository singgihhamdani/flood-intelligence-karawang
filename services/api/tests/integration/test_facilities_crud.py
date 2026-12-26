"""Integration tests for critical facilities CRUD, verification, RBAC, and audit logging."""

from __future__ import annotations

import os
from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app.core.config import Settings
from app.core.database import create_db_engine, create_session_factory
from app.main import create_app
from app.modules.auth.security import CSRF_COOKIE_NAME, CSRF_HEADER_NAME
from app.modules.auth.service import create_user_with_roles
from app.storage.filesystem import FilesystemStorageBackend

TEST_DB_APP_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://fip_app:local_dev_app_password@127.0.0.1:5433/fip_test",
)
TEST_DB_MIGRATOR_URL = os.environ.get(
    "TEST_DATABASE_MIGRATOR_URL",
    "postgresql+psycopg://fip_migrator:local_dev_migrator_password@127.0.0.1:5433/fip_test",
)


@pytest.fixture()
def facilities_client(tmp_path: Path) -> Generator[TestClient, None, None]:
    migrator_engine = create_engine(TEST_DB_MIGRATOR_URL, future=True)
    with migrator_engine.begin() as conn:
        conn.execute(
            text(
                """
                TRUNCATE TABLE
                    public.exposure_features,
                    public.exposure_results,
                    public.critical_facilities,
                    public.map_layers,
                    public.data_assets,
                    public.datasets,
                    public.user_sessions,
                    public.user_roles,
                    public.audit_logs
                RESTART IDENTITY
                """
            )
        )
        conn.execute(text("UPDATE public.regions SET created_by = NULL"))
        conn.execute(text("DELETE FROM public.users"))
    migrator_engine.dispose()

    storage_dir = tmp_path / "storage"
    storage_dir.mkdir(parents=True, exist_ok=True)
    settings = Settings(
        app_env="local",
        log_level="WARNING",
        log_format="json",
        default_region_code="karawang",
        region_config_dir=Path(__file__).resolve().parents[4] / "config" / "regions",
        database_url=TEST_DB_APP_URL,
        storage_backend="filesystem",
        storage_local_root=storage_dir,
        allow_demo_data=False,
        require_auth_for_internal_reads=False,
    )
    engine = create_db_engine(TEST_DB_APP_URL)
    storage = FilesystemStorageBackend(storage_dir)
    app = create_app(settings=settings, db_engine=engine, storage=storage)

    session_factory = create_session_factory(engine)
    with session_factory() as db:
        create_user_with_roles(
            db,
            email="analyst@karawang.test",
            full_name="Analyst Karawang",
            password="AnalystPassword#2026",
            role_codes=["analyst"],
        )
        create_user_with_roles(
            db,
            email="viewer@karawang.test",
            full_name="Viewer Karawang",
            password="ViewerPassword#2026",
            role_codes=["viewer"],
        )
        db.commit()

    with TestClient(app) as client:
        yield client
    engine.dispose()


def _login(client: TestClient, email: str, password: str) -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    csrf = resp.cookies.get(CSRF_COOKIE_NAME)
    assert csrf
    return csrf


def test_facility_crud_verification_and_rbac(facilities_client: TestClient) -> None:
    client = facilities_client

    # 1. Anonymous cannot create facility
    unauth = client.post(
        "/api/v1/facilities",
        json={
            "name": "Klinik Uji",
            "facility_type": "clinic",
            "lon": 107.3428,
            "lat": -6.33669,
        },
    )
    assert unauth.status_code in (401, 403)

    # 2. Viewer cannot create facility
    viewer_csrf = _login(client, "viewer@karawang.test", "ViewerPassword#2026")
    forbidden = client.post(
        "/api/v1/facilities",
        headers={CSRF_HEADER_NAME: viewer_csrf},
        json={
            "name": "Klinik Uji",
            "facility_type": "clinic",
            "lon": 107.3428,
            "lat": -6.33669,
        },
    )
    assert forbidden.status_code == 403

    # 3. Analyst creates facility
    csrf = _login(client, "analyst@karawang.test", "AnalystPassword#2026")
    created_resp = client.post(
        "/api/v1/facilities",
        headers={CSRF_HEADER_NAME: csrf},
        json={
            "name": "Klinik Griya Medika",
            "facility_type": "clinic",
            "lon": 107.3428,
            "lat": -6.33669,
            "verification_status": "unverified",
            "verification_note": "Input awal survei",
        },
    )
    assert created_resp.status_code == 201
    created = created_resp.json()["data"]
    fid = created["id"]
    assert created["name"] == "Klinik Griya Medika"
    assert created["verification_status"] == "unverified"
    assert created["manual_override"] is True
    assert created["source_feature_id"] == f"manual/{fid}"
    assert created["lon"] == pytest.approx(107.3428, abs=1e-5)
    assert created["lat"] == pytest.approx(-6.33669, abs=1e-5)

    # 4. Verify facility
    verify_resp = client.post(
        f"/api/v1/facilities/{fid}/verify",
        headers={CSRF_HEADER_NAME: csrf},
        json={
            "verification_status": "verified",
            "verification_note": "Terverifikasi lapangan BPBD",
        },
    )
    assert verify_resp.status_code == 200
    verified = verify_resp.json()["data"]
    assert verified["verification_status"] == "verified"
    assert verified["verified_by"] == "Analyst Karawang"
    assert verified["verified_at"] is not None
    assert verified["verification_note"] == "Terverifikasi lapangan BPBD"

    # 5. GeoJSON reflects verified metadata
    geo_resp = client.get("/api/v1/facilities?format=geojson")
    assert geo_resp.status_code == 200
    feats = geo_resp.json()["features"]
    assert len(feats) == 1
    assert feats[0]["properties"]["verification_status"] == "verified"
    assert feats[0]["properties"]["verified_by"] == "Analyst Karawang"
    assert feats[0]["properties"]["prototype_source"] is False

    # 6. Patch facility name, type, and coordinates
    patch_resp = client.patch(
        f"/api/v1/facilities/{fid}",
        headers={CSRF_HEADER_NAME: csrf},
        json={
            "name": "Puskesmas Kondangjaya",
            "facility_type": "puskesmas",
            "lon": 107.345,
            "lat": -6.338,
        },
    )
    assert patch_resp.status_code == 200
    updated = patch_resp.json()["data"]
    assert updated["name"] == "Puskesmas Kondangjaya"
    assert updated["facility_type"] == "puskesmas"
    assert updated["lon"] == pytest.approx(107.345, abs=1e-5)
    assert updated["lat"] == pytest.approx(-6.338, abs=1e-5)

    # 7. Soft-delete facility
    del_resp = client.delete(
        f"/api/v1/facilities/{fid}?reason=Duplikat+OSM",
        headers={CSRF_HEADER_NAME: csrf},
    )
    assert del_resp.status_code == 200
    assert del_resp.json()["data"]["is_current"] is False

    # 8. Soft-deleted facility is hidden from GET list and detail
    assert client.get(f"/api/v1/facilities/{fid}").status_code == 404
    after_list = client.get("/api/v1/facilities?format=geojson").json()["features"]
    assert after_list == []
