"""Unit tests for shared P3 GEE modules: collections, Sentinel-1 archive, hotspots, exposure."""

from __future__ import annotations

from typing import Any

import pytest

from app.geoprocessing.gee.collections import (
    DYNAMIC_WORLD,
    JRC_GSW,
    OPEN_BUILDINGS_V3,
    SENTINEL1_GRD,
    WORLDCOVER_V200,
    WORLDPOP_GP_100M,
)
from app.geoprocessing.gee.exposure import (
    build_open_buildings_for_aoi,
    select_latest_worldpop_indonesia,
)
from app.geoprocessing.gee.sentinel1 import (
    LAND_CONTEXT_AQUACULTURE_WATER,
    LAND_CONTEXT_CROPLAND,
    LAND_CONTEXT_OTHER,
    LAND_CONTEXT_SETTLEMENT,
    Sentinel1ArchiveConfig,
    build_hotspot_candidate_polygons,
    build_landcover_and_water_masks,
    build_sentinel1_inundation_archive,
)


class _RecordingNode:
    """Minimal chainable fake Earth Engine object recording calls and executing map callbacks."""

    def __init__(self, kind: str, log: list[tuple[str, tuple[Any, ...], dict[str, Any]]]) -> None:
        self._kind = kind
        self._log = log

    def __call__(self, *args: Any, **kwargs: Any) -> _RecordingNode:
        self._log.append((self._kind, args, kwargs))
        return _RecordingNode(f"{self._kind}()", self._log)

    def __getattr__(self, name: str) -> Any:
        def _method(*args: Any, **kwargs: Any) -> Any:
            self._log.append((f"{self._kind}.{name}", args, kwargs))
            # Execute map callbacks once with a synthetic element so inner logic is exercised.
            if name == "map" and args and callable(args[0]):
                cb = args[0]
                cb(_RecordingNode(f"{self._kind}_item", self._log))
            if name == "getInfo":
                return 2020
            return _RecordingNode(f"{self._kind}.{name}", self._log)

        return _method


class _FakeEE:
    """Fake `ee` module covering Image, ImageCollection, FeatureCollection, Filter, Join."""

    def __init__(self) -> None:
        self.log: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []
        self.Image = _RecordingNode("Image", self.log)
        self.ImageCollection = _RecordingNode("ImageCollection", self.log)
        self.Feature = _RecordingNode("Feature", self.log)
        self.FeatureCollection = _RecordingNode("FeatureCollection", self.log)
        self.Filter = _RecordingNode("Filter", self.log)
        self.Terrain = _RecordingNode("Terrain", self.log)
        self.Number = _RecordingNode("Number", self.log)
        self.String = _RecordingNode("String", self.log)
        self.Algorithms = _RecordingNode("Algorithms", self.log)
        self.Join = _RecordingNode("Join", self.log)
        self.Reducer = _RecordingNode("Reducer", self.log)


def test_p3_collection_specs_have_verified_metadata() -> None:
    specs = [
        SENTINEL1_GRD,
        WORLDCOVER_V200,
        DYNAMIC_WORLD,
        JRC_GSW,
        OPEN_BUILDINGS_V3,
        WORLDPOP_GP_100M,
    ]
    for spec in specs:
        assert spec.asset_id, f"Missing asset_id on {spec.name}"
        assert spec.license, f"Missing license on {spec.name}"
        assert spec.citation, f"Missing citation on {spec.name}"
        assert spec.native_crs == "EPSG:4326"

    assert SENTINEL1_GRD.asset_id == "COPERNICUS/S1_GRD"
    assert WORLDCOVER_V200.asset_id == "ESA/WorldCover/v200"
    assert JRC_GSW.asset_id == "JRC/GSW1_4/GlobalSurfaceWater"
    assert OPEN_BUILDINGS_V3.asset_id == "GOOGLE/Research/open-buildings/v3/polygons"
    assert WORLDPOP_GP_100M.asset_id == "WorldPop/GP/100m/pop"


def test_sentinel1_config_manifest_params() -> None:
    cfg = Sentinel1ArchiveConfig(
        baseline_start="2017-01-01",
        baseline_end="2023-12-17",
        analysis_start="2023-12-17",
        analysis_end="2026-12-16",
    )
    params = cfg.to_manifest_params()
    assert params["speckle_radius_m"] == 30.0
    assert params["anomaly_drop_db"] == 2.5
    assert params["absolute_water_max_db"] == -15.0
    assert params["steep_slope_deg"] == 15.0
    assert params["export_scale_m"] == 20.0
    assert (
        LAND_CONTEXT_SETTLEMENT,
        LAND_CONTEXT_CROPLAND,
        LAND_CONTEXT_AQUACULTURE_WATER,
        LAND_CONTEXT_OTHER,
    ) == (1, 2, 3, 4)


def test_build_landcover_and_water_masks_uses_adr025_sources() -> None:
    ee_fake = _FakeEE()
    aoi = _RecordingNode("aoi", ee_fake.log)

    masks = build_landcover_and_water_masks(ee_fake, aoi)
    assert set(masks.keys()) == {
        "permanent_water",
        "aquaculture",
        "steep_slope",
        "exclude_mask",
        "settlement_flag",
        "cropland_flag",
        "land_context",
    }

    called_collections = [args[0] for name, args, _ in ee_fake.log if name == "ImageCollection"]
    called_images = [args[0] for name, args, _ in ee_fake.log if name == "Image" and args]
    assert WORLDCOVER_V200.asset_id in called_collections
    assert "COPERNICUS/DEM/GLO30" in called_collections
    assert JRC_GSW.asset_id in called_images
    assert any(name == "Terrain.slope" for name, _, _ in ee_fake.log)


def test_build_sentinel1_archive_applies_seasonal_orbit_baseline_and_thresholds() -> None:
    ee_fake = _FakeEE()
    aoi = _RecordingNode("aoi", ee_fake.log)
    cfg = Sentinel1ArchiveConfig()
    masks = build_landcover_and_water_masks(ee_fake, aoi)

    archive = build_sentinel1_inundation_archive(ee_fake, aoi, config=cfg, masks=masks)
    assert set(archive.keys()) == {
        "baseline_collection",
        "analysis_collection",
        "obs_count",
        "detect_count",
        "freq_ratio",
        "first_detected_yyyymmdd",
        "last_detected_yyyymmdd",
    }

    # Verify Sentinel-1 GRD IW VV 10 m filters, speckle filter, join, and anomaly thresholds.
    filter_calls = [(name, args, kwargs) for name, args, kwargs in ee_fake.log if "Filter." in name]
    assert any(args == ("instrumentMode", "IW") for _, args, _ in filter_calls)
    assert any(args == ("transmitterReceiverPolarisation", "VV") for _, args, _ in filter_calls)
    assert any(args == ("resolution_meters", 10) for _, args, _ in filter_calls)
    assert any(
        kwargs == {"leftField": "orbit_season", "rightField": "orbit_season"}
        for _, _, kwargs in filter_calls
    )
    assert any(
        name.endswith(".focal_median") and kwargs.get("radius") == 30.0
        for name, _, kwargs in ee_fake.log
    )
    assert any(name == "Join.saveFirst" for name, _, _ in ee_fake.log)
    assert any(name.endswith(".subtract") and args == (2.5,) for name, args, _ in ee_fake.log)
    assert any(name.endswith(".lte") and args == (-15.0,) for name, args, _ in ee_fake.log)


def test_build_hotspot_candidate_polygons_applies_mmu_and_gee_reducer_names() -> None:
    ee_fake = _FakeEE()
    aoi = _RecordingNode("aoi", ee_fake.log)
    img = _RecordingNode("raster", ee_fake.log)

    candidates = build_hotspot_candidate_polygons(
        ee_fake,
        aoi,
        obs_count_img=img,
        detect_count_img=img,
        freq_ratio_img=img,
        first_date_img=img,
        last_date_img=img,
        land_context_img=img,
        min_detections=3,
        min_frequency=0.05,
        min_obs=10,
        min_mapping_unit_m2=5000.0,
        scale_m=20.0,
        crs="EPSG:32748",
    )
    assert candidates is not None

    # 5000 m2 at 20 m pixel (400 m2) -> 12 connected pixels (round(12.5) == 12)
    assert any(
        name.endswith(".reproject") and kwargs == {"crs": "EPSG:32748", "scale": 20.0}
        for name, _, kwargs in ee_fake.log
    )
    assert any(
        name.endswith(".connectedPixelCount") and kwargs == {"maxSize": 256, "eightConnected": True}
        for name, _, kwargs in ee_fake.log
    )
    assert any(
        name.endswith(".reduceToVectors")
        and kwargs.get("crs") == "EPSG:32748"
        and kwargs.get("scale") == 20.0
        for name, _, kwargs in ee_fake.log
    )

    # Confirm GEE multi-band combined reducer property names (`<band>_<reducer>`) are queried.
    get_props = {args[0] for name, args, _ in ee_fake.log if name.endswith(".get") and args}
    assert {"detect_max_max", "first_yyyymmdd_min", "last_yyyymmdd_max"} <= get_props
    assert {"max_detect_max", "min_first_yyyymmdd", "max_last_yyyymmdd"}.isdisjoint(get_props)


def test_exposure_builders_filter_open_buildings_and_worldpop() -> None:
    ee_fake = _FakeEE()
    target = _RecordingNode("target_geom", ee_fake.log)

    buildings = build_open_buildings_for_aoi(ee_fake, target, min_confidence=0.65, buffer_m=200.0)
    assert buildings is not None
    assert any(
        name == "target_geom.buffer" and args == (200.0, 10) for name, args, _ in ee_fake.log
    )
    assert any(
        name == "FeatureCollection" and args == (OPEN_BUILDINGS_V3.asset_id,)
        for name, args, _ in ee_fake.log
    )
    assert any(
        name == "Filter.gte" and args == ("confidence", 0.65) for name, args, _ in ee_fake.log
    )

    pop_img, year = select_latest_worldpop_indonesia(ee_fake, target, country_code="IDN")
    assert pop_img is not None
    assert year == pytest.approx(2020)
    assert any(
        name == "ImageCollection" and args == (WORLDPOP_GP_100M.asset_id,)
        for name, args, _ in ee_fake.log
    )
    assert any(name == "Filter.eq" and args == ("country", "IDN") for name, args, _ in ee_fake.log)


def test_importer_n4_n5_n6_metadata_satisfies_db_check_constraints() -> None:
    """Ensure N4/N5/N6 external_import metadata matches Dataset & AnalysisRun CHECK rules."""
    from pathlib import Path
    from typing import Literal

    from app.geoprocessing.gee.manifest import (
        AssetType,
        DataOrigin,
        ExportManifest,
        ManifestArtifact,
        ManifestSourceCollection,
    )
    from app.geoprocessing.vector.ingest import VerifiedManifest
    from app.modules.catalog.importer import _infer_external_dataset_meta

    allowed_data_types = {"raster", "vector", "tabular", "timeseries"}
    allowed_analysis_types = {
        "terrain",
        "hand",
        "rainfall_aggregation",
        "flood_detection",
        "inundation_frequency",
        "inundation_hotspots",
        "exposure",
        "risk_assessment",
        "hand_scenario",
        "aoi_setup",
        "hydro_units",
    }

    cases: list[tuple[str, str, DataOrigin, bool, AssetType, str, Literal["N4", "N5", "N6"]]] = [
        (
            "PD-06-07",
            "karawang-s1-inundation-archive",
            "processed",
            False,
            "cog",
            "s1_freq_ratio_20m_32748.tif",
            "N4",
        ),
        (
            "PD-08",
            "karawang-inundation-hotspot-candidates",
            "processed",
            False,
            "geojson",
            "inundation_hotspot_candidates.geojson",
            "N5",
        ),
        (
            "PD-11-12",
            "karawang-exposure-inputs",
            "modeled",
            True,
            "geojson",
            "karawang_open_buildings_hotspots.geojson",
            "N6",
        ),
    ]
    for dataset_id, slug, origin, proto, asset_type, filename, nb_id in cases:
        manifest = ExportManifest(
            dataset_id=dataset_id,
            dataset_slug=slug,
            region_code="karawang",
            aoi_scope="detection",
            prototype_source=proto,
            visibility="internal",
            data_origin=origin,
            methodology_code="test_meth",
            methodology_version="v0-prototype",
            validation_status="unvalidated",
            notebook_id=nb_id,
            notebook_path=f"notebooks/{nb_id}.ipynb",
            git_commit="abc1234",
            crs_epsg=32748,
            executed_at="2026-12-16T12:00:00Z",
            executed_by="tester",
            source_collections=[
                ManifestSourceCollection(
                    collection_id="TEST/COL",
                    name="Test Collection",
                    license="CC BY 4.0",
                )
            ],
            parameters={},
            artifacts=[ManifestArtifact(filename=filename, asset_type=asset_type)],
            limitations="Prototype unvalidated test manifest.",
        )
        verified = VerifiedManifest(
            manifest_path=Path("manifest.json"),
            raw=manifest.model_dump(),
            dataset_id=manifest.dataset_id,
            dataset_slug=manifest.dataset_slug,
            region_code=manifest.region_code,
            prototype_source=manifest.prototype_source,
            visibility=manifest.visibility,
            data_origin=manifest.data_origin,
            limitations=manifest.limitations,
            artifacts=[],
            skipped_optional_artifacts=[],
            checks=[],
        )
        meta = _infer_external_dataset_meta(verified)
        assert meta["data_type"] in allowed_data_types
        assert meta["analysis_type"] in allowed_analysis_types
