"""Integration tests for P4: synthetic exposure (zero double-count), E2 precision guard,
append-only hotspot reviews + RBAC/CSRF, calendar rolling rainfall, MVT buildings, and overview."""

from __future__ import annotations

import os
from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from geoalchemy2.elements import WKTElement
from pyproj import Transformer
from shapely.geometry import MultiPolygon, Point, Polygon, box
from shapely.ops import transform as shapely_transform
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import DBAPIError

from app.core.config import Settings
from app.core.database import create_db_engine, create_session_factory
from app.main import create_app
from app.modules.areas.models import AdministrativeArea
from app.modules.auth.security import CSRF_COOKIE_NAME, CSRF_HEADER_NAME
from app.modules.auth.service import create_user_with_roles
from app.modules.catalog.models import AnalysisRun, DataAsset, Dataset, Methodology
from app.modules.exposure.engine import compute_hotspot_and_village_exposure
from app.modules.hotspots.models import InundationHotspot, InundationHotspotArea
from app.modules.hydrology.models import HydrologicalUnit
from app.modules.rainfall.models import RainfallObservation
from app.modules.reference.models import Building, CriticalFacility, PopulationGrid
from app.modules.regions.models import Region

TEST_DB_APP_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://fip_app:local_dev_app_password@127.0.0.1:5433/fip_test",
)
TEST_DB_MIGRATOR_URL = os.environ.get(
    "TEST_DATABASE_MIGRATOR_URL",
    "postgresql+psycopg://fip_migrator:local_dev_migrator_password@127.0.0.1:5433/fip_test",
)

# Metric EPSG:32748 anchor inside Karawang (roughly 107.30 E, -6.30 S)
_X0 = 754000.0
_Y0 = 9303000.0
_TO_4326 = Transformer.from_crs("EPSG:32748", "EPSG:4326", always_xy=True).transform


def _utm_box_4326(dx0: float, dy0: float, dx1: float, dy1: float) -> Polygon:
    return shapely_transform(_TO_4326, box(_X0 + dx0, _Y0 + dy0, _X0 + dx1, _Y0 + dy1))


def _utm_pt_4326(dx: float, dy: float) -> Point:
    return shapely_transform(_TO_4326, Point(_X0 + dx, _Y0 + dy))


@pytest.fixture()
def p4_env(tmp_path: Path) -> Generator[tuple[TestClient, dict[str, str]], None, None]:
    """Reset fip_test and seed deterministic synthetic geometries in EPSG:32748 for exact math."""
    migrator = create_engine(TEST_DB_MIGRATOR_URL, future=True)
    with migrator.begin() as conn:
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
    migrator.dispose()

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
        session_cookie_secure=False,
    )

    engine = create_db_engine(TEST_DB_APP_URL)
    session_factory = create_session_factory(engine)
    ids: dict[str, str] = {}

    with session_factory() as db:
        create_user_with_roles(
            db,
            email="analyst@test.local",
            full_name="Analyst P4",
            password="Password#1234",
            role_codes=["analyst"],
        )
        create_user_with_roles(
            db,
            email="viewer@test.local",
            full_name="Viewer P4",
            password="Password#1234",
            role_codes=["viewer"],
        )

        region = db.execute(select(Region).where(Region.code == "karawang")).scalar_one()
        meth = db.execute(
            select(Methodology).where(Methodology.code == "inundation_hotspots")
        ).scalar_one()

        ds = Dataset(
            slug="test-p4-synthetic",
            name="Synthetic P4 Test Dataset",
            provider="Unit Test",
            source_type="derived",
            data_type="vector",
            data_origin="processed",
            license="Internal Test",
            limitations="Synthetic geometry fixture",
            status="available",
            quality_status="passed",
            visibility="internal",
            prototype_source=True,
            is_demo=False,
        )
        db.add(ds)
        db.flush()

        asset = DataAsset(
            dataset_id=ds.id,
            version=1,
            asset_key="synthetic_fixture",
            asset_type="geojson",
            storage_uri="file:///synthetic.geojson",
            status="available",
            is_current=True,
        )
        db.add(asset)
        db.flush()

        # Synthetic 200 m x 200 m village (area = 40,000 m²) inside district & regency.
        village_poly = _utm_box_4326(0, 0, 200, 200)
        district_poly = _utm_box_4326(-50, -50, 250, 250)

        regency = AdministrativeArea(
            code="IDN.REG.1",
            name="Kabupaten Karawang",
            level="regency",
            region_id=region.id,
            geom=WKTElement(MultiPolygon([district_poly]).wkt, srid=4326),
            area_m2=90000.0,
            source_asset_id=asset.id,
            valid_from=datetime(2025, 1, 1, tzinfo=UTC).date(),
            is_current=True,
        )
        db.add(regency)
        db.flush()

        district = AdministrativeArea(
            code="IDN.DIST.1",
            name="Telukjambe Barat",
            level="district",
            region_id=region.id,
            parent_id=regency.id,
            geom=WKTElement(MultiPolygon([district_poly]).wkt, srid=4326),
            area_m2=90000.0,
            source_asset_id=asset.id,
            valid_from=datetime(2025, 1, 1, tzinfo=UTC).date(),
            is_current=True,
        )
        db.add(district)
        db.flush()

        village = AdministrativeArea(
            code="IDN.VILL.1",
            name="Karangligar",
            level="village",
            region_id=region.id,
            parent_id=district.id,
            geom=WKTElement(MultiPolygon([village_poly]).wkt, srid=4326),
            area_m2=40000.0,
            source_asset_id=asset.id,
            valid_from=datetime(2025, 1, 1, tzinfo=UTC).date(),
            is_current=True,
        )
        db.add(village)
        db.flush()

        # Sub-basin for calendar-window rainfall test.
        hu = HydrologicalUnit(
            region_id=region.id,
            code="hybas8_test_down",
            name="Sub-DAS Hilir Uji",
            level="sub_basin",
            role="downstream",
            geom=WKTElement(MultiPolygon([district_poly]).wkt, srid=4326),
            area_m2=90000.0,
            source_asset_id=asset.id,
            is_current=True,
        )
        db.add(hu)
        db.flush()

        # Rainfall with intentional 3-day gap (Jan 3, 4, 5 missing!).
        rain_dates = [
            (datetime(2026, 1, 1, tzinfo=UTC), 10.0),
            (datetime(2026, 1, 2, tzinfo=UTC), 20.0),
            (datetime(2026, 1, 6, tzinfo=UTC), 30.0),
        ]
        for dt, mm in rain_dates:
            db.add(
                RainfallObservation(
                    dataset_id=ds.id,
                    asset_id=asset.id,
                    observation_kind="grid_zonal",
                    hydrological_unit_id=hu.id,
                    period_start=dt,
                    period_end=dt + timedelta(days=1),
                    aggregation="daily",
                    aggregation_tz="UTC",
                    statistic="mean",
                    value_mm=mm,
                    data_origin="satellite_estimate",
                    quality_flag="ok",
                )
            )

        run = AnalysisRun(
            analysis_type="inundation_hotspots",
            region_id=region.id,
            methodology_id=meth.id,
            parameters={"test": True},
            status="completed",
            data_origin="processed",
            validation_status="unvalidated",
            limitations="Synthetic test run",
        )
        db.add(run)
        db.flush()

        # Two OVERLAPPING settlement hotspots inside the 200x200 village:
        # Hotspot A: [0..100, 0..100] (10,000 m²)
        # Hotspot B: [50..150, 0..100] (10,000 m²) -> overlap = 5,000 m², ST_Union = 15,000 m²!
        hs_a_poly = _utm_box_4326(0, 0, 100, 100)
        hs_b_poly = _utm_box_4326(50, 0, 150, 100)
        # Third cropland hotspot outside overlap [150..200, 150..200] (2,500 m²)
        hs_crop_poly = _utm_box_4326(150, 150, 200, 200)

        hs_a = InundationHotspot(
            region_id=region.id,
            analysis_run_id=run.id,
            hotspot_code="KRW-HS-0001",
            geom=WKTElement(MultiPolygon([hs_a_poly]).wkt, srid=4326),
            centroid=WKTElement(_utm_pt_4326(50, 50).wkt, srid=4326),
            area_m2=10000.0,
            evidence_class="satellite_indicated",
            observation_count=200,
            detection_count=30,
            frequency_ratio=0.15,
            land_context="settlement",
            physical_indicators={"hand_mean_m": 1.1, "distance_to_river_min_m": 120.0},
            flags=[],
            explanation="Hotspot A sintetis permukiman.",
            review_status="unreviewed",
            within_region=True,
            is_current=True,
        )
        hs_b = InundationHotspot(
            region_id=region.id,
            analysis_run_id=run.id,
            hotspot_code="KRW-HS-0002",
            geom=WKTElement(MultiPolygon([hs_b_poly]).wkt, srid=4326),
            centroid=WKTElement(_utm_pt_4326(100, 50).wkt, srid=4326),
            area_m2=10000.0,
            evidence_class="satellite_indicated",
            observation_count=200,
            detection_count=20,
            frequency_ratio=0.10,
            land_context="mixed",
            physical_indicators={"hand_mean_m": 1.8},
            flags=[],
            explanation="Hotspot B sintetis campuran.",
            review_status="unreviewed",
            within_region=True,
            is_current=True,
        )
        hs_crop = InundationHotspot(
            region_id=region.id,
            analysis_run_id=run.id,
            hotspot_code="KRW-HS-0003",
            geom=WKTElement(MultiPolygon([hs_crop_poly]).wkt, srid=4326),
            centroid=WKTElement(_utm_pt_4326(175, 175).wkt, srid=4326),
            area_m2=2500.0,
            evidence_class="satellite_indicated",
            observation_count=200,
            detection_count=40,
            frequency_ratio=0.20,
            land_context="cropland",
            physical_indicators={"hand_mean_m": 0.5},
            flags=["cropland_seasonal_flooding_possible"],
            explanation="Hotspot C sintetis sawah.",
            review_status="unreviewed",
            within_region=True,
            is_current=True,
        )
        db.add_all([hs_a, hs_b, hs_crop])
        db.flush()

        for hs_obj, ov_area in ((hs_a, 10000.0), (hs_b, 10000.0), (hs_crop, 2500.0)):
            db.add(
                InundationHotspotArea(
                    hotspot_id=hs_obj.id, admin_area_id=village.id, overlap_m2=ov_area
                )
            )
            db.add(
                InundationHotspotArea(
                    hotspot_id=hs_obj.id, admin_area_id=district.id, overlap_m2=ov_area
                )
            )
            db.add(
                InundationHotspotArea(
                    hotspot_id=hs_obj.id, admin_area_id=regency.id, overlap_m2=ov_area
                )
            )

        # Single 200x200 population grid cell covering exact village with 400 persons.
        # Under settlement_and_mixed ST_Union = 15,000 m² -> expected pop = 400 * (15/40) = 150.0!
        db.add(
            PopulationGrid(
                region_id=region.id,
                geom=WKTElement(village_poly.wkt, srid=4326),
                population=400.0,
                reference_year=2020,
                cell_size_m=200.0,
                admin_area_id=village.id,
                source_asset_id=asset.id,
            )
        )

        # 3 buildings: B1 in Hotspot A only, B2 in overlap A∩B, B3 outside all hotspots.
        for fid, bpoly in (
            ("b1", _utm_box_4326(10, 10, 20, 20)),
            ("b2", _utm_box_4326(70, 40, 80, 50)),
            ("b3", _utm_box_4326(10, 160, 20, 170)),
        ):
            db.add(
                Building(
                    region_id=region.id,
                    geom=WKTElement(MultiPolygon([bpoly]).wkt, srid=4326),
                    area_m2=100.0,
                    confidence=0.9,
                    admin_area_id=village.id,
                    source_asset_id=asset.id,
                    source_feature_id=fid,
                )
            )

        # 2 critical facilities: F1 in overlap A∩B, F2 outside all hotspots.
        db.add_all(
            [
                CriticalFacility(
                    region_id=region.id,
                    name="SDN Karangligar 1",
                    facility_type="school",
                    geom=WKTElement(_utm_pt_4326(75, 50).wkt, srid=4326),
                    admin_area_id=village.id,
                    source_asset_id=asset.id,
                    source_feature_id="f1",
                ),
                CriticalFacility(
                    region_id=region.id,
                    name="Puskesmas Luar",
                    facility_type="puskesmas",
                    geom=WKTElement(_utm_pt_4326(20, 170).wkt, srid=4326),
                    admin_area_id=village.id,
                    source_asset_id=asset.id,
                    source_feature_id="f2",
                ),
            ]
        )
        db.flush()

        # Run real EPSG:32748 exposure engine!
        compute_hotspot_and_village_exposure(db, region_code="karawang")
        db.commit()

        ids = {
            "district_id": str(district.id),
            "village_id": str(village.id),
            "hydro_id": str(hu.id),
            "hs_a_id": str(hs_a.id),
            "hs_b_id": str(hs_b.id),
            "hs_crop_id": str(hs_crop.id),
            "hs_a_lon": str(_utm_pt_4326(25, 25).x),
            "hs_a_lat": str(_utm_pt_4326(25, 25).y),
        }

    engine.dispose()
    app = create_app(settings=settings)
    with TestClient(app) as client:
        yield client, ids


def _login(client: TestClient, email: str, password: str) -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    csrf = resp.cookies.get(CSRF_COOKIE_NAME)
    assert isinstance(csrf, str) and len(csrf) > 0
    return csrf


@pytest.mark.integration
def test_p4_synthetic_exposure_zero_double_counting_and_mvt(
    p4_env: tuple[TestClient, dict[str, str]],
) -> None:
    client, ids = p4_env

    # 1. Verify AOI & village ranking have exact ST_Union exposure (NO double counting!)
    exp_resp = client.get("/api/v1/exposure/summary")
    assert exp_resp.status_code == 200
    sm = exp_resp.json()["data"]["settlement_and_mixed"]
    assert sm["buildings"] == 2
    assert sm["total_buildings_in_aoi"] == 3
    assert sm["facilities"] == 1
    assert sm["total_facilities_in_aoi"] == 2
    # Exact areal proportion: 400 * (15,000 / 40,000) = 150.0 (within 0.5 persons tolerance)
    assert abs(sm["population_estimated"] - 150.0) < 0.5
    assert sm["population_estimated"] <= sm["total_population_in_aoi"]

    # Village ranking reflects exact same metrics
    rank_resp = client.get("/api/v1/hotspots/village-ranking?land_scope=settlement_and_mixed")
    assert rank_resp.status_code == 200
    items = rank_resp.json()["data"]
    assert len(items) == 1
    assert items[0]["village_name"] == "Karangligar"
    assert items[0]["hotspot_count"] == 2
    assert items[0]["exposed_buildings"] == 2
    assert items[0]["exposed_facilities"] == 1
    assert abs(items[0]["exposed_population"] - 150.0) < 0.5

    # 2. MVT buildings tile returns 204 below zoom 13 and 200 MVT at zoom 14 for synthetic point
    low_z = client.get("/api/v1/tiles/buildings/10/817/529.pbf")
    assert low_z.status_code == 204

    import math

    lon = float(ids["hs_a_lon"])
    lat = float(ids["hs_a_lat"])
    z = 14
    n = 1 << z
    tx = int((lon + 180.0) / 360.0 * n)
    lat_rad = math.radians(lat)
    ty = int((1.0 - math.asinh(math.tan(lat_rad)) / math.pi) / 2.0 * n)
    mvt_resp = client.get(f"/api/v1/tiles/buildings/{z}/{tx}/{ty}.pbf")
    assert mvt_resp.status_code == 200
    assert mvt_resp.headers["content-type"] == "application/vnd.mapbox-vector-tile"
    assert len(mvt_resp.content) > 0


@pytest.mark.integration
def test_p4_event_precision_guard_review_state_machine_and_append_only(
    p4_env: tuple[TestClient, dict[str, str]],
) -> None:
    client, ids = p4_env

    # Default filter excludes cropland
    list_sm = client.get("/api/v1/hotspots?land_context=settlement_and_mixed")
    assert list_sm.status_code == 200
    assert list_sm.json()["meta"]["total"] == 2

    list_all = client.get("/api/v1/hotspots?land_context=all")
    assert list_all.status_code == 200
    assert list_all.json()["meta"]["total"] == 3

    # Viewer cannot review (403)
    viewer_csrf = _login(client, "viewer@test.local", "Password#1234")
    r_forbid = client.post(
        f"/api/v1/hotspots/{ids['hs_b_id']}/reviews",
        json={"to_status": "rejected", "reason": "Viewer tidak boleh review"},
        headers={CSRF_HEADER_NAME: viewer_csrf},
    )
    assert r_forbid.status_code == 403

    # Login as analyst
    analyst_csrf = _login(client, "analyst@test.local", "Password#1234")

    # Missing CSRF -> 403
    r_nocsrf = client.post(
        f"/api/v1/hotspots/{ids['hs_b_id']}/reviews",
        json={"to_status": "rejected", "reason": "Pantulan atap pabrik"},
    )
    assert r_nocsrf.status_code == 403

    # Coarse 'district' verified flood event MUST NOT link or promote individual hotspots!
    ev_coarse = client.post(
        "/api/v1/flood-events",
        json={
            "title": "Rekap DIBI Banjir Kecamatan Telukjambe Barat",
            "event_start": "2025-02-15T00:00:00+07:00",
            "location_precision": "district",
            "admin_area_id": ids["district_id"],
            "source_type": "bnpb",
            "source_reference": "DIBI-2025-001",
            "verification_status": "verified",
        },
        headers={CSRF_HEADER_NAME: analyst_csrf},
    )
    assert ev_coarse.status_code == 201
    assert ev_coarse.json()["data"]["linked_hotspot_ids"] == []
    assert ev_coarse.json()["data"]["promoted_hotspot_ids"] == []

    # Precise 'exact' verified flood event inside Hotspot A DOES link & promote to 'confirmed'!
    ev_exact = client.post(
        "/api/v1/flood-events",
        json={
            "title": "Genangan Permukiman Karangligar RT 02",
            "event_start": "2025-02-20T00:00:00+07:00",
            "location_precision": "exact",
            "lon": float(ids["hs_a_lon"]),
            "lat": float(ids["hs_a_lat"]),
            "source_type": "bpbd",
            "source_reference": "BPBD-KRW-2025-09",
            "reported_depth_cm": 60,
            "verification_status": "verified",
        },
        headers={CSRF_HEADER_NAME: analyst_csrf},
    )
    assert ev_exact.status_code == 201
    ev_data = ev_exact.json()["data"]
    assert ids["hs_a_id"] in ev_data["linked_hotspot_ids"]
    assert ids["hs_a_id"] in ev_data["promoted_hotspot_ids"]

    hs_a_detail = client.get(f"/api/v1/hotspots/{ids['hs_a_id']}").json()["data"]
    assert hs_a_detail["evidence_class"] == "confirmed"
    assert hs_a_detail["reported_event_count"] == 1

    # Reject Hotspot B with valid reason
    rev_ok = client.post(
        f"/api/v1/hotspots/{ids['hs_b_id']}/reviews",
        json={"to_status": "rejected", "reason": "Hasil cek citra: kolam retensi permanen"},
        headers={CSRF_HEADER_NAME: analyst_csrf},
    )
    assert rev_ok.status_code == 201
    review_id = rev_ok.json()["data"]["review"]["id"]
    assert rev_ok.json()["data"]["hotspot"]["review_status"] == "rejected"

    # Active filter excludes rejected Hotspot B (leaving only Hotspot A in settlement_and_mixed!)
    list_after = client.get(
        "/api/v1/hotspots?land_context=settlement_and_mixed&review_status=active"
    )
    assert list_after.json()["meta"]["total"] == 1
    assert list_after.json()["data"][0]["id"] == ids["hs_a_id"]

    # Append-only trigger blocks UPDATE and DELETE on inundation_hotspot_reviews!
    migrator = create_engine(TEST_DB_MIGRATOR_URL, future=True)
    try:
        with pytest.raises(DBAPIError, match="append-only"), migrator.begin() as conn:
            conn.execute(
                text(
                    "UPDATE public.inundation_hotspot_reviews "
                    "SET reason = 'tampered' WHERE id = :rid"
                ),
                {"rid": str(UUID(review_id))},
            )
    finally:
        migrator.dispose()


@pytest.mark.integration
def test_p4_calendar_rolling_rainfall_window_with_missing_days_and_overview(
    p4_env: tuple[TestClient, dict[str, str]],
) -> None:
    client, ids = p4_env

    ts_resp = client.get(
        f"/api/v1/rainfall/timeseries?zone_kind=hydrological_unit"
        f"&zone_id={ids['hydro_id']}&start_date=2026-01-01&end_date=2026-01-06"
    )
    assert ts_resp.status_code == 200
    series = ts_resp.json()["data"]["series"]
    assert len(series) == 3

    by_date = {p["date"]: p for p in series}
    # On 2026-01-06 after missing Jan 3..5:
    # Calendar 3-day window = [Jan 4, Jan 5, Jan 6] => 30.0 mm (NOT 60.0 from ROWS BETWEEN!)
    # Calendar 7-day window = [Dec 31..Jan 6] => 10 + 20 + 30 = 60.0 mm!
    assert by_date["2026-01-06"]["rolling_3d_mm"] == 30.0
    assert by_date["2026-01-06"]["rolling_7d_mm"] == 60.0

    # Overview returns live Karawang P4 numbers (no fabricated placeholders!)
    ov = client.get("/api/v1/overview").json()["data"]
    ind_map = {i["key"]: i for i in ov["indicators"]}
    assert ind_map["hotspots_satellite_indicated"]["status"] == "available"
    assert ind_map["hotspots_satellite_indicated"]["value"] == 2
    assert ind_map["exposure_buildings"]["status"] == "available"
    assert ind_map["exposure_buildings"]["value"] == 2
    assert ind_map["rainfall_subbasin_latest"]["status"] == "available"
    assert ind_map["rainfall_subbasin_latest"]["value"] == 60.0
    # No flood events inserted yet -> honest unavailable!
    assert ind_map["flood_events_verified"]["status"] == "unavailable"
    assert ind_map["flood_events_verified"]["value"] is None
    assert ov["top_villages"]["status"] == "available"
    assert ov["top_villages"]["items"][0]["village_name"] == "Karangligar"
