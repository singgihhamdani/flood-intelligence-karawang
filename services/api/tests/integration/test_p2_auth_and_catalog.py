"""Integration tests for P2 auth (401/403/CSRF/RBAC), audit append-only, import, and APIs."""

from __future__ import annotations

import json
import os
from collections.abc import Generator
from pathlib import Path

import geopandas as gpd
import pytest
from fastapi.testclient import TestClient
from shapely.geometry import Polygon
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

from app.core.config import Settings
from app.core.database import create_db_engine, create_session_factory
from app.geoprocessing.vector.ingest import compute_sha256
from app.main import create_app
from app.modules.auth.security import CSRF_COOKIE_NAME, CSRF_HEADER_NAME
from app.modules.auth.service import create_user_with_roles
from app.modules.catalog.importer import import_admin_boundaries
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
def p2_env(tmp_path: Path) -> Generator[tuple[TestClient, Path], None, None]:
    """Ensure fip_test is migrated to head and clean volatile test rows after each run."""
    migrator_engine = create_engine(TEST_DB_MIGRATOR_URL, future=True)
    with migrator_engine.begin() as conn:
        # Clean volatile tables without cascading into seeded regions/roles/methodologies.
        conn.execute(
            text(
                """
                TRUNCATE TABLE
                    public.exposure_features,
                    public.exposure_results,
                    public.inundation_hotspot_reviews,
                    public.inundation_hotspot_evidence,
                    public.inundation_hotspot_areas,
                    public.inundation_hotspots,
                    public.flood_event_areas,
                    public.flood_events,
                    public.rainfall_observations,
                    public.population_grids,
                    public.buildings,
                    public.critical_facilities,
                    public.rivers,
                    public.hydrological_units,
                    public.administrative_areas,
                    public.analysis_run_inputs,
                    public.analysis_runs,
                    public.data_quality_checks,
                    public.map_layers,
                    public.data_assets,
                    public.datasets,
                    public.processing_logs,
                    public.processing_jobs,
                    public.user_sessions,
                    public.user_roles,
                    public.audit_logs
                RESTART IDENTITY
                """
            )
        )
        conn.execute(text("UPDATE public.regions SET created_by = NULL"))
        conn.execute(text("DELETE FROM public.users"))
        conn.execute(
            text(
                """
                UPDATE public.regions
                SET admin_aoi = NULL,
                    detection_aoi = NULL,
                    hydro_aoi = NULL,
                    default_view = ST_MakeEnvelope(107.08, -6.60, 107.65, -5.93, 4326),
                    hydro_view = ST_MakeEnvelope(106.95, -7.25, 107.95, -5.85, 4326),
                    settings = jsonb_set(
                        jsonb_set(settings, '{default_view_is_approximate}', 'true'::jsonb),
                        '{hydro_view_is_approximate}', 'true'::jsonb
                    )
                WHERE code = 'karawang'
                """
            )
        )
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
            email="admin@karawang.test",
            full_name="Admin Test",
            password="AdminPassword#2026",
            role_codes=["admin"],
        )
        create_user_with_roles(
            db,
            email="analyst@karawang.test",
            full_name="Analyst Test",
            password="AnalystPassword#2026",
            role_codes=["analyst"],
        )
        create_user_with_roles(
            db,
            email="viewer@karawang.test",
            full_name="Viewer Test",
            password="ViewerPassword#2026",
            role_codes=["viewer"],
        )
        db.commit()

    with TestClient(app) as client:
        yield client, storage_dir

    engine.dispose()


@pytest.mark.integration
def test_auth_login_csrf_rbac_and_append_only_audit(p2_env: tuple[TestClient, Path]) -> None:
    client, _storage_dir = p2_env

    # 1. Unauthenticated access to protected endpoints -> RFC 9457 401
    r_me = client.get("/api/v1/auth/me")
    assert r_me.status_code == 401
    assert r_me.headers["content-type"].startswith("application/problem+json")

    assert client.get("/api/v1/audit-logs").status_code == 401
    assert client.get("/api/v1/processing-jobs").status_code == 401

    # 2. Invalid credentials -> 401
    r_bad = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@karawang.test", "password": "wrong-password"},
    )
    assert r_bad.status_code == 401

    # 3. Login as viewer -> 200, /me works, /audit-logs & /processing-jobs -> 403
    r_viewer = client.post(
        "/api/v1/auth/login",
        json={"email": "viewer@karawang.test", "password": "ViewerPassword#2026"},
    )
    assert r_viewer.status_code == 200
    assert r_viewer.json()["data"]["roles"] == ["viewer"]
    assert client.get("/api/v1/auth/me").status_code == 200
    assert client.get("/api/v1/audit-logs").status_code == 403
    assert client.get("/api/v1/processing-jobs").status_code == 403

    # 4. Logout WITHOUT X-CSRF-Token -> 403 csrf-invalid
    r_logout_no_csrf = client.post("/api/v1/auth/logout")
    assert r_logout_no_csrf.status_code == 403
    assert "csrf" in r_logout_no_csrf.json()["type"]

    # 5. Logout WITH matching X-CSRF-Token -> 200 and session revoked
    csrf_val = client.cookies.get(CSRF_COOKIE_NAME)
    assert csrf_val
    r_logout_ok = client.post("/api/v1/auth/logout", headers={CSRF_HEADER_NAME: csrf_val})
    assert r_logout_ok.status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 401

    # 6. Login as analyst -> /processing-jobs 200, /audit-logs 403
    r_analyst = client.post(
        "/api/v1/auth/login",
        json={"email": "analyst@karawang.test", "password": "AnalystPassword#2026"},
    )
    assert r_analyst.status_code == 200
    assert client.get("/api/v1/processing-jobs").status_code == 200
    assert client.get("/api/v1/audit-logs").status_code == 403

    # 7. Login as admin -> /audit-logs 200
    r_admin = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@karawang.test", "password": "AdminPassword#2026"},
    )
    assert r_admin.status_code == 200
    r_audits = client.get("/api/v1/audit-logs")
    assert r_audits.status_code == 200
    assert r_audits.json()["meta"]["total"] >= 4

    # 8. Verify audit_logs append-only enforcement for fip_app role
    app_engine = create_db_engine(TEST_DB_APP_URL)
    with pytest.raises(DBAPIError), app_engine.begin() as conn:
        conn.execute(text("DELETE FROM public.audit_logs"))
    app_engine.dispose()


@pytest.mark.integration
def test_vector_import_versioning_search_and_adr035_guard(
    p2_env: tuple[TestClient, Path], tmp_path: Path
) -> None:
    client, storage_dir = p2_env

    # Build a tiny synthetic Karawang GeoPackage fixture (with 1 regency, 1 district, 2 villages).
    inbox_dir = tmp_path / "inbox_pd01"
    inbox_dir.mkdir(parents=True, exist_ok=True)
    gpkg_path = inbox_dir / "karawang_admin_boundaries.gpkg"

    regency_gdf = gpd.GeoDataFrame(
        {
            "code": ["IDN.012.015"],
            "name": ["Karawang"],
            "level": ["regency"],
            "parent_code": ["IDN.012"],
        },
        geometry=[Polygon([(107.2, -6.4), (107.4, -6.4), (107.4, -6.2), (107.2, -6.2)])],
        crs="EPSG:4326",
    )
    district_gdf = gpd.GeoDataFrame(
        {
            "code": ["IDN.012.015.001"],
            "name": ["Telukjambe Timur"],
            "level": ["district"],
            "parent_code": ["IDN.012.015"],
        },
        geometry=[Polygon([(107.25, -6.35), (107.35, -6.35), (107.35, -6.25), (107.25, -6.25)])],
        crs="EPSG:4326",
    )
    village_gdf = gpd.GeoDataFrame(
        {
            "code": ["IDN.012.015.001.001", "IDN.012.015.001.002"],
            "name": ["Sukaharja", "Karangligar"],
            "level": ["village", "village"],
            "parent_code": ["IDN.012.015.001", "IDN.012.015.001"],
        },
        geometry=[
            Polygon([(107.25, -6.35), (107.30, -6.35), (107.30, -6.25), (107.25, -6.25)]),
            Polygon([(107.30, -6.35), (107.35, -6.35), (107.35, -6.25), (107.30, -6.25)]),
        ],
        crs="EPSG:4326",
    )
    regency_gdf.to_file(gpkg_path, layer="adm2_regency", driver="GPKG")
    district_gdf.to_file(gpkg_path, layer="adm3_districts", driver="GPKG")
    village_gdf.to_file(gpkg_path, layer="adm4_villages", driver="GPKG")

    manifest_path = inbox_dir / "manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "dataset_id": "PD-01",
                "dataset_slug": "karawang-admin-boundaries-hdx-cod-ab",
                "region_code": "karawang",
                "prototype_source": True,
                "visibility": "internal",
                "data_origin": "reported",
                "source": {"provider": "HDX COD-AB", "license": "CC BY-IGO"},
                "artifacts": [
                    {
                        "filename": gpkg_path.name,
                        "asset_type": "geopackage",
                        "crs_epsg": 4326,
                        "sha256": compute_sha256(gpkg_path),
                    }
                ],
                "limitations": "Non-resmi prototype.",
            }
        ),
        encoding="utf-8",
    )

    engine = create_db_engine(TEST_DB_APP_URL)
    storage = FilesystemStorageBackend(storage_dir)
    session_factory = create_session_factory(engine)
    with session_factory() as db:
        s1 = import_admin_boundaries(db, storage, manifest_path, app_env="local")
        assert s1.features_loaded == 4
        assert s1.quality_status == "passed"

        # Forced re-import must create v2 and mark v1 superseded (non-destructive FR-15).
        s2 = import_admin_boundaries(db, storage, manifest_path, app_env="local", force=True)
        assert s2.features_loaded == 4
    engine.dispose()

    # Check live endpoints: /regions/current, /areas/search, /layers, /datasets, /overview
    r_reg = client.get("/api/v1/regions/current")
    assert r_reg.status_code == 200
    assert r_reg.json()["data"]["default_view"]["is_approximate"] is False

    r_search = client.get("/api/v1/areas/search", params={"q": "Karangligar"})
    assert r_search.status_code == 200
    found = r_search.json()["data"]
    assert len(found) >= 1
    assert found[0]["name"] == "Karangligar"
    assert found[0]["parent_name"] == "Telukjambe Timur"

    r_geojson = client.get("/api/v1/areas", params={"level": "village", "format": "geojson"})
    assert r_geojson.status_code == 200
    assert r_geojson.json()["type"] == "FeatureCollection"
    assert len(r_geojson.json()["features"]) == 2

    r_layers = client.get("/api/v1/layers")
    assert r_layers.status_code == 200
    admin_layer = next(
        item
        for item in r_layers.json()["data"]["layers"]
        if item["slug"] == "karawang-admin-boundaries"
    )
    assert admin_layer["status"] == "available"

    r_ds = client.get("/api/v1/datasets/karawang-admin-boundaries-hdx-cod-ab")
    assert r_ds.status_code == 200
    ds_payload = r_ds.json()["data"]
    assert ds_payload["latest_version"] == 2
    assert len(ds_payload["assets"]) == 2
    assert any(a["status"] == "superseded" for a in ds_payload["assets"])

    # Verify ADR-035 guard on PATCH /datasets/{slug} (prototype_source=true -> public rejected 422)
    r_login = client.post(
        "/api/v1/auth/login",
        json={"email": "analyst@karawang.test", "password": "AnalystPassword#2026"},
    )
    assert r_login.status_code == 200
    csrf_val = client.cookies.get(CSRF_COOKIE_NAME)
    assert csrf_val

    r_pub = client.patch(
        "/api/v1/datasets/karawang-admin-boundaries-hdx-cod-ab",
        json={"visibility": "public"},
        headers={CSRF_HEADER_NAME: csrf_val},
    )
    assert r_pub.status_code == 422
    assert "prototype-public-forbidden" in r_pub.json()["type"]

    r_ok = client.patch(
        "/api/v1/datasets/karawang-admin-boundaries-hdx-cod-ab",
        json={"limitations": "Updated prototype limitation note."},
        headers={CSRF_HEADER_NAME: csrf_val},
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["data"]["limitations"] == "Updated prototype limitation note."
