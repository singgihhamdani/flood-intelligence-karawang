"""Unit tests for official RTRW 2025 Sempadan Sungai layer & API contract."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.database import get_db
from app.main import create_app
from app.modules.auth.dependencies import require_internal_read_access
from app.modules.catalog.registry import get_p1_layer_registry
from app.modules.hotspots.classifier import build_hotspot_explanation
from app.modules.hydrology import router as hydrology_router
from app.storage.filesystem import FilesystemStorageBackend


def test_registry_includes_sempadan_sungai_and_omits_dist_river() -> None:
    layers = get_p1_layer_registry(allow_demo_data=False)
    by_slug = {layer.slug: layer for layer in layers}
    assert "karawang-sempadan-sungai-rtrw" in by_slug
    assert "karawang-dist-river-30m" not in by_slug

    semp = by_slug["karawang-sempadan-sungai-rtrw"]
    assert semp.group_code == "rivers_hydrology"
    assert semp.layer_type == "geojson"
    assert semp.prototype_source is False
    assert semp.data_origin == "reported"


def test_sempadan_sungai_endpoint_returns_404_when_not_imported(
    sample_settings: Settings,
    tmp_storage: FilesystemStorageBackend,
) -> None:
    hydrology_router._SEMPADAN_GEOJSON_CACHE.clear()
    app = create_app(
        settings=sample_settings,
        db_engine=MagicMock(),
        storage=tmp_storage,
    )

    mock_db = MagicMock()
    mock_db.execute.return_value.scalar_one_or_none.return_value = None
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[require_internal_read_access] = lambda: None

    client = TestClient(app)
    resp = client.get("/api/v1/hydrological-units/sempadan-sungai?format=geojson")
    assert resp.status_code == 404
    assert "sempadan-sungai-not-imported" in resp.json()["type"]


def test_sempadan_sungai_endpoint_serves_geojson_and_filters_wadmkc(
    sample_settings: Settings,
    tmp_storage: FilesystemStorageBackend,
) -> None:
    hydrology_router._SEMPADAN_GEOJSON_CACHE.clear()
    payload: dict[str, Any] = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "id": "rtrw2025-k09b-1",
                "properties": {
                    "ksmpdn_code": "K09B",
                    "sempadan_label": "Sempadan Sungai",
                    "pola_ruang": "Kawasan Permukiman Perkotaan",
                    "wadmkc": "Kecamatan Telukjambe Barat",
                    "area_ha_calc": 12.5,
                },
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [[107.2, -6.3], [107.21, -6.3], [107.21, -6.31], [107.2, -6.3]]
                    ],
                },
            },
            {
                "type": "Feature",
                "id": "rtrw2025-k09b-2",
                "properties": {
                    "ksmpdn_code": "K09B",
                    "sempadan_label": "Sempadan Sungai",
                    "pola_ruang": "Kawasan Tanaman Pangan",
                    "wadmkc": "Kecamatan Pangkalan",
                    "area_ha_calc": 8.4,
                },
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [[107.18, -6.45], [107.19, -6.45], [107.19, -6.46], [107.18, -6.45]]
                    ],
                },
            },
        ],
    }
    storage_uri = tmp_storage.put_bytes(
        "sempadan/display.geojson",
        json.dumps(payload).encode("utf-8"),
    )

    app = create_app(
        settings=sample_settings,
        db_engine=MagicMock(),
        storage=tmp_storage,
    )
    fake_asset = SimpleNamespace(
        id="00000000-0000-0000-0000-000000000001",
        checksum_sha256="abc123",
        storage_uri=storage_uri,
    )
    mock_db = MagicMock()
    mock_db.execute.return_value.scalar_one_or_none.return_value = fake_asset
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[require_internal_read_access] = lambda: None

    client = TestClient(app)

    resp_all = client.get("/api/v1/hydrological-units/sempadan-sungai?format=geojson")
    assert resp_all.status_code == 200
    assert len(resp_all.json()["features"]) == 2

    resp_filtered = client.get(
        "/api/v1/hydrological-units/sempadan-sungai?format=geojson&wadmkc=telukjambe"
    )
    assert resp_filtered.status_code == 200
    feats = resp_filtered.json()["features"]
    assert len(feats) == 1
    assert feats[0]["properties"]["wadmkc"] == "Kecamatan Telukjambe Barat"


def test_hotspot_explanation_prefers_rtrw_sempadan_and_demnas() -> None:
    text_in = build_hotspot_explanation(
        evidence_class="confirmed",
        land_context="settlement",
        observation_count=1123,
        detection_count=48,
        frequency_ratio=0.0427,
        reported_event_count=2,
        hand_mean_m=0.8,
        slope_mean_deg=0.7,
        distance_to_river_min_m=35.0,
        flags=[],
        in_river_sempadan=True,
        river_sempadan_overlap_pct=62.5,
        dem_source="DEMNAS Resmi BIG v1.0 Float32 (8 m, EGM2008)",
    )
    assert "DEMNAS BIG 8 m" in text_in
    assert "Sempadan Sungai RTRW 2025 (K09B, tumpang-tindih 62.5%)" in text_in
    assert "jarak minimum ke sungai" not in text_in

    text_out = build_hotspot_explanation(
        evidence_class="satellite_indicated",
        land_context="mixed",
        observation_count=1123,
        detection_count=20,
        frequency_ratio=0.0178,
        reported_event_count=0,
        hand_mean_m=2.1,
        slope_mean_deg=0.9,
        distance_to_river_min_m=180.0,
        flags=[],
        in_river_sempadan=False,
        river_sempadan_overlap_pct=0.0,
        dem_source="DEMNAS Resmi BIG v1.0 Float32 (8 m, EGM2008)",
    )
    assert "di luar kawasan Sempadan Sungai RTRW 2025 (K09B)" in text_out
