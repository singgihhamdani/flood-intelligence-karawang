"""API contract tests for P1 endpoints (/regions/current, /overview, /layers)."""

from __future__ import annotations

from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.errors import PROBLEM_MEDIA_TYPE
from app.core.region_config import RegionConfig
from app.main import create_app
from app.storage.filesystem import FilesystemStorageBackend


def test_regions_current_returns_karawang_config(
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
        resp = client.get("/api/v1/regions/current")

    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["code"] == "karawang"
    assert data["metric_epsg"] == 32748
    assert data["timezone"] == "Asia/Jakarta"
    assert data["default_view"]["is_approximate"] is True
    assert data["prototype_mode"] is True


def test_overview_contract_is_truthful_with_no_fake_numbers(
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
        resp = client.get("/api/v1/overview")

    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["freshness"]["status"] == "unavailable"
    assert data["top_villages"]["status"] == "unavailable"
    assert data["top_villages"]["items"] == []
    assert len(data["indicators"]) >= 4
    for ind in data["indicators"]:
        assert ind["status"] == "unavailable"
        assert ind["value"] is None
        assert ind["unavailable_reason"]


def test_layers_returns_9_groups_and_hides_demo_when_disabled(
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
        resp = client.get("/api/v1/layers")
        assert resp.status_code == 200
        data = resp.json()["data"]
        group_codes = [g["code"] for g in data["groups"]]
        assert len(group_codes) == 9
        assert "inundation_hotspots" in group_codes
        assert all(not layer["is_demo"] for layer in data["layers"])

        # Demo GeoJSON endpoint must return 404 when ALLOW_DEMO_DATA=false
        demo_resp = client.get("/api/v1/layers/demo-karawang-test-grid-1km/geojson")
        assert demo_resp.status_code == 404
        assert demo_resp.headers["content-type"].startswith(PROBLEM_MEDIA_TYPE)

        # Unknown layer slug returns RFC 9457 404
        missing = client.get("/api/v1/layers/nonexistent-layer")
        assert missing.status_code == 404
        assert missing.headers["content-type"].startswith(PROBLEM_MEDIA_TYPE)


def test_layers_exposes_labeled_demo_grid_only_when_allowed(
    sample_settings: Settings,
    dummy_engine: MagicMock,
    tmp_storage: FilesystemStorageBackend,
    karawang_region: RegionConfig,
) -> None:
    demo_settings = sample_settings.model_copy(update={"allow_demo_data": True})
    app = create_app(
        settings=demo_settings,
        db_engine=dummy_engine,
        storage=tmp_storage,
        region_config=karawang_region,
    )
    with TestClient(app) as client:
        resp = client.get("/api/v1/layers")
        assert resp.status_code == 200
        demo_layers = [lyr for lyr in resp.json()["data"]["layers"] if lyr["is_demo"]]
        assert len(demo_layers) == 1
        assert demo_layers[0]["data_origin"] == "demo"
        assert demo_layers[0]["name"].startswith("DEMO —")

        geojson_resp = client.get("/api/v1/layers/demo-karawang-test-grid-1km/geojson")
        assert geojson_resp.status_code == 200
        fc = geojson_resp.json()
        assert fc["type"] == "FeatureCollection"
        assert len(fc["features"]) == 16
        assert all(f["properties"]["is_demo"] is True for f in fc["features"])
