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
        "anomaly_stack",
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


def test_sentinel1_v1_validated_uses_dual_pol_rolling_monthly_and_orbit_norm() -> None:
    ee_fake = _FakeEE()
    aoi = _RecordingNode("aoi", ee_fake.log)
    rtrw_crop = _RecordingNode("rtrw_crop", ee_fake.log)
    rtrw_aqua = _RecordingNode("rtrw_aqua", ee_fake.log)

    cfg = Sentinel1ArchiveConfig.v1_validated()
    assert cfg.baseline_start == "2017-01-01"
    assert cfg.analysis_start == "2017-01-01"
    assert cfg.baseline_mode == "rolling_monthly"
    assert cfg.use_dual_pol_vh is True
    assert cfg.normalize_orbit_overlap is True
    assert cfg.export_scale_m == 10.0

    masks = build_landcover_and_water_masks(
        ee_fake, aoi, rtrw_cropland_fc=rtrw_crop, rtrw_aquaculture_fc=rtrw_aqua
    )
    archive = build_sentinel1_inundation_archive(ee_fake, aoi, config=cfg, masks=masks)
    assert "freq_ratio" in archive

    filter_calls = [(name, args, kwargs) for name, args, kwargs in ee_fake.log if "Filter." in name]
    assert any(args == ("transmitterReceiverPolarisation", "VH") for _, args, _ in filter_calls)
    assert any(
        kwargs == {"leftField": "orbit_month", "rightField": "orbit_month"}
        for _, _, kwargs in filter_calls
    )
    assert any(name.endswith(".paint") for name, _, _ in ee_fake.log)


def test_adaptive_mmu_and_bpbd_validation_on_10m_cogs(tmp_path: Any) -> None:
    import geopandas as gpd
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin

    from app.geoprocessing.gee.hotspot_vectorize import (
        validate_hotspots_against_bpbd,
        vectorize_hotspots_from_n4_cogs,
    )

    n4_dir = tmp_path / "n4"
    n4_dir.mkdir()

    # 30x30 grid at 10 m resolution in EPSG:32748 around Karawang (750000, 9300000).
    h, w = 30, 30
    transform = from_origin(750000.0, 9300000.0, 10.0, 10.0)
    obs = np.full((h, w), 25, dtype=np.uint16)
    det = np.zeros((h, w), dtype=np.uint16)
    freq = np.zeros((h, w), dtype=np.float32)
    first_dt = np.zeros((h, w), dtype=np.int32)
    last_dt = np.zeros((h, w), dtype=np.int32)
    lc = np.full((h, w), LAND_CONTEXT_CROPLAND, dtype=np.uint8)

    # Polygon A: 4x5 pixels = 2,000 m² in SETTLEMENT -> MUST BE KEPT under adaptive MMU (1,500 m²)
    det[2:6, 2:7] = 5
    freq[2:6, 2:7] = 0.20
    first_dt[2:6, 2:7] = 20200225
    last_dt[2:6, 2:7] = 20250115
    lc[2:6, 2:7] = LAND_CONTEXT_SETTLEMENT

    # Polygon B: 4x5 pixels = 2,000 m² in CROPLAND -> MUST BE DROPPED under adaptive MMU (5,000 m²)
    det[15:19, 15:20] = 5
    freq[15:19, 15:20] = 0.20
    first_dt[15:19, 15:20] = 20200225
    last_dt[15:19, 15:20] = 20250115
    lc[15:19, 15:20] = LAND_CONTEXT_CROPLAND

    def _write(name: str, arr: Any, nodata: float | int) -> None:
        with rasterio.open(
            n4_dir / name,
            "w",
            driver="GTiff",
            height=h,
            width=w,
            count=1,
            dtype=arr.dtype,
            crs="EPSG:32748",
            transform=transform,
            nodata=nodata,
        ) as dst:
            dst.write(arr, 1)

    _write("s1_obs_count_10m_32748.tif", obs, 0)
    _write("s1_detect_count_10m_32748.tif", det, 0)
    _write("s1_freq_ratio_10m_32748.tif", freq, -9999.0)
    _write("s1_first_detected_10m_32748.tif", first_dt, 0)
    _write("s1_last_detected_10m_32748.tif", last_dt, 0)
    _write("land_context_10m_32748.tif", lc, 0)

    res = vectorize_hotspots_from_n4_cogs(
        n4_dir,
        min_detections=3,
        min_frequency=0.05,
        min_obs=10,
        adaptive_mmu=True,
        mmu_settlement_m2=1500.0,
        mmu_cropland_m2=5000.0,
    )
    assert res.kept_polygon_count == 1
    assert float(res.gdf_wgs84.iloc[0]["frac_settlement"]) == pytest.approx(1.0)
    assert float(res.gdf_wgs84.iloc[0]["area_m2"]) == pytest.approx(2000.0)

    # Validate against synthetic BPBD CSV containing a precise verified point inside Polygon A.
    pt = res.gdf_wgs84.geometry.iloc[0].representative_point()
    bpbd_csv = tmp_path / "bpbd.csv"
    bpbd_csv.write_text(
        "title,location_precision,lon,lat,verification_status\n"
        f"Banjir Uji,exact,{pt.x},{pt.y},verified\n",
        encoding="utf-8",
    )
    val = validate_hotspots_against_bpbd(res.gdf_wgs84, bpbd_csv, metric_epsg=32748)
    assert isinstance(res.gdf_wgs84, gpd.GeoDataFrame)
    assert val.recall_precise == 1.0
    assert val.precision_settlement_mixed == 1.0
    assert val.meets_v1_validated_targets is True
    assert val.recommended_methodology_version == "v1-validated"


def test_unpack_s1_anomaly_stack_creates_canonical_single_band_cogs(tmp_path: Any) -> None:
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin

    from app.geoprocessing.gee.hotspot_vectorize import unpack_s1_anomaly_stack_if_needed

    n4_dir = tmp_path / "n4_stack"
    n4_dir.mkdir()
    h, w = 16, 16
    transform = from_origin(750000.0, 9300000.0, 10.0, 10.0)
    stack = np.zeros((4, h, w), dtype=np.float32)
    stack[0, 2:6, 2:6] = 7.0
    stack[1, :, :] = -9999.0
    stack[1, 2:6, 2:6] = 0.25
    stack[2, 2:6, 2:6] = 20200225.0
    stack[3, 2:6, 2:6] = 20250115.0

    with rasterio.open(
        n4_dir / "s1_anomaly_stack_10m_32748.tif",
        "w",
        driver="GTiff",
        height=h,
        width=w,
        count=4,
        dtype="float32",
        crs="EPSG:32748",
        transform=transform,
        nodata=-9999.0,
    ) as dst:
        dst.write(stack)

    unpacked = unpack_s1_anomaly_stack_if_needed(n4_dir)
    assert set(unpacked) == {
        "s1_detect_count_10m_32748.tif",
        "s1_freq_ratio_10m_32748.tif",
        "s1_first_detected_10m_32748.tif",
        "s1_last_detected_10m_32748.tif",
    }
    with rasterio.open(n4_dir / "s1_detect_count_10m_32748.tif") as ds_det:
        assert ds_det.dtypes == ("uint16",)
        assert int(ds_det.read(1)[3, 3]) == 7
    with rasterio.open(n4_dir / "s1_freq_ratio_10m_32748.tif") as ds_fr:
        assert ds_fr.dtypes == ("float32",)
        assert float(ds_fr.read(1)[3, 3]) == pytest.approx(0.25)
        assert float(ds_fr.read(1)[0, 0]) == pytest.approx(-9999.0)


def test_two_stage_materialized_baseline_asset_and_3band_unpack(tmp_path: Any) -> None:
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin

    from app.geoprocessing.gee.hotspot_vectorize import unpack_s1_anomaly_stack_if_needed
    from app.geoprocessing.gee.sentinel1 import (
        build_s1_baseline_asset_image,
        build_s1_detection_from_baseline_asset,
    )

    ee_fake = _FakeEE()
    aoi = _RecordingNode("aoi", ee_fake.log)
    cfg = Sentinel1ArchiveConfig.v1_validated()
    masks = build_landcover_and_water_masks(ee_fake, aoi)

    baseline_img = build_s1_baseline_asset_image(ee_fake, aoi, config=cfg, orbit_numbers=[98, 127])
    det = build_s1_detection_from_baseline_asset(
        ee_fake,
        aoi,
        baseline_asset_img=baseline_img,
        orbit_numbers=[98, 127],
        config=cfg,
        masks=masks,
    )
    assert set(det.keys()) == {
        "analysis_collection",
        "obs_count",
        "detect_count",
        "first_detected_yyyymmdd",
        "last_detected_yyyymmdd",
        "detect_dates_stack",
    }
    # Confirm zero Join.saveFirst calls in the 2-stage pipeline.
    assert not any(name == "Join.saveFirst" for name, _, _ in ee_fake.log)

    # Verify 3-band `s1_detect_dates_stack` unpacking + local `freq_ratio` derivation from `obs`.
    n4_dir = tmp_path / "n4_3band"
    n4_dir.mkdir()
    h, w = 12, 12
    transform = from_origin(750000.0, 9300000.0, 10.0, 10.0)
    obs = np.zeros((h, w), dtype=np.uint16)
    obs[2:6, 2:6] = 20
    with rasterio.open(
        n4_dir / "s1_obs_count_10m_32748.tif",
        "w",
        driver="GTiff",
        height=h,
        width=w,
        count=1,
        dtype="uint16",
        crs="EPSG:32748",
        transform=transform,
        nodata=0,
    ) as dst:
        dst.write(obs, 1)

    stack3 = np.zeros((3, h, w), dtype=np.int32)
    stack3[0, 2:6, 2:6] = 5
    stack3[1, 2:6, 2:6] = 20200225
    stack3[2, 2:6, 2:6] = 20250115
    with rasterio.open(
        n4_dir / "s1_detect_dates_stack_10m_32748.tif",
        "w",
        driver="GTiff",
        height=h,
        width=w,
        count=3,
        dtype="int32",
        crs="EPSG:32748",
        transform=transform,
        nodata=0,
    ) as dst:
        dst.write(stack3)

    unpacked = unpack_s1_anomaly_stack_if_needed(n4_dir)
    assert set(unpacked) == {
        "s1_detect_count_10m_32748.tif",
        "s1_first_detected_10m_32748.tif",
        "s1_last_detected_10m_32748.tif",
        "s1_freq_ratio_10m_32748.tif",
    }
    with rasterio.open(n4_dir / "s1_freq_ratio_10m_32748.tif") as ds_fr:
        arr_fr = ds_fr.read(1)
        assert float(arr_fr[3, 3]) == pytest.approx(5.0 / 20.0)
        assert float(arr_fr[0, 0]) == pytest.approx(-9999.0)


def test_merge_three_period_chunks_and_unpack(tmp_path: Any) -> None:
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin

    from app.geoprocessing.gee.hotspot_vectorize import unpack_s1_anomaly_stack_if_needed

    n4_dir = tmp_path / "n4_chunks"
    n4_dir.mkdir()
    h, w = 8, 8
    transform = from_origin(750000.0, 9300000.0, 10.0, 10.0)

    obs = np.full((h, w), 100, dtype=np.uint16)
    with rasterio.open(
        n4_dir / "s1_obs_count_10m_32748.tif",
        "w",
        driver="GTiff",
        height=h,
        width=w,
        count=1,
        dtype="uint16",
        crs="EPSG:32748",
        transform=transform,
        nodata=0,
    ) as dst:
        dst.write(obs, 1)

    chunks = [
        ("2017_2019", 2, 20180210, 20190301),
        ("2020_2022", 6, 20200225, 20210220),
        ("2023_2025", 4, 20230228, 20250115),
    ]
    for label, det_val, f_val, l_val in chunks:
        arr = np.zeros((3, h, w), dtype=np.int32)
        arr[0, 2:4, 2:4] = det_val
        arr[1, 2:4, 2:4] = f_val
        arr[2, 2:4, 2:4] = l_val
        with rasterio.open(
            n4_dir / f"s1_detect_dates_{label}_10m_32748.tif",
            "w",
            driver="GTiff",
            height=h,
            width=w,
            count=3,
            dtype="int32",
            crs="EPSG:32748",
            transform=transform,
            nodata=0,
        ) as dst:
            dst.write(arr)

    unpacked = unpack_s1_anomaly_stack_if_needed(n4_dir)
    assert set(unpacked) == {
        "s1_detect_count_10m_32748.tif",
        "s1_first_detected_10m_32748.tif",
        "s1_last_detected_10m_32748.tif",
        "s1_freq_ratio_10m_32748.tif",
    }
    with rasterio.open(n4_dir / "s1_detect_count_10m_32748.tif") as d_det:
        assert int(d_det.read(1)[2, 2]) == 12
    with rasterio.open(n4_dir / "s1_first_detected_10m_32748.tif") as d_f:
        assert int(d_f.read(1)[2, 2]) == 20180210
    with rasterio.open(n4_dir / "s1_last_detected_10m_32748.tif") as d_l:
        assert int(d_l.read(1)[2, 2]) == 20250115
    with rasterio.open(n4_dir / "s1_freq_ratio_10m_32748.tif") as d_fr:
        assert float(d_fr.read(1)[2, 2]) == pytest.approx(0.12)


def test_context_adaptive_rtrw_e3_guard_and_village_validation(tmp_path: Any) -> None:
    import geopandas as gpd
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin
    from shapely.geometry import box

    from app.geoprocessing.gee.hotspot_vectorize import (
        validate_hotspots_against_bpbd,
        vectorize_hotspots_from_n4_cogs,
    )

    n4_dir = tmp_path / "n4_ctx"
    n2_dir = tmp_path / "n2_ctx"
    n4_dir.mkdir()
    n2_dir.mkdir()

    # 60x60 grid at 10 m resolution in EPSG:32748 (600 m x 600 m)
    h, w = 60, 60
    x0, y0 = 750000.0, 9300000.0
    transform = from_origin(x0, y0, 10.0, 10.0)

    obs = np.full((h, w), 500, dtype=np.uint16)
    det = np.zeros((h, w), dtype=np.uint16)
    freq = np.zeros((h, w), dtype=np.float32)
    first_dt = np.zeros((h, w), dtype=np.int32)
    last_dt = np.zeros((h, w), dtype=np.int32)
    lc = np.full((h, w), LAND_CONTEXT_OTHER, dtype=np.uint8)

    # N2 E3 rasters at same extent
    hand = np.full((h, w), 1.0, dtype=np.float32)
    dem = np.full((h, w), 5.0, dtype=np.float32)
    slope = np.full((h, w), 0.5, dtype=np.float32)
    rel_elev = np.full((h, w), -0.2, dtype=np.float32)
    dist_river = np.full((h, w), 150.0, dtype=np.float32)

    # Patch 1 (rows 2..7, cols 2..7 => 2,500 m²): WorldCover=OTHER, RTRW=builtup_rtrw,
    # freq=0.015, det=8 -> rescued as SETTLEMENT, passes E3 guard.
    det[2:7, 2:7] = 8
    freq[2:7, 2:7] = 0.015
    first_dt[2:7, 2:7] = 20210220
    last_dt[2:7, 2:7] = 20250115

    # Patch 2 (rows 12..17, cols 2..7 => 2,500 m²): RTRW=aquaculture, freq=0.25 -> HARD EXCLUDED.
    det[12:17, 2:7] = 120
    freq[12:17, 2:7] = 0.25
    first_dt[12:17, 2:7] = 20180101
    last_dt[12:17, 2:7] = 20250115

    # Patch 3 (rows 22..32, cols 2..12): cropland, freq=0.045 -> dropped by crop freq 0.07.
    lc[22:32, 2:12] = LAND_CONTEXT_CROPLAND
    det[22:32, 2:12] = 22
    freq[22:32, 2:12] = 0.045
    first_dt[22:32, 2:12] = 20190101
    last_dt[22:32, 2:12] = 20250115

    # Patch 4 (rows 2..12, cols 22..32): cropland, HAND=5m & dist=800m -> dropped by E3 guard.
    lc[2:12, 22:32] = LAND_CONTEXT_CROPLAND
    det[2:12, 22:32] = 42
    freq[2:12, 22:32] = 0.085
    first_dt[2:12, 22:32] = 20190101
    last_dt[2:12, 22:32] = 20250115
    hand[2:12, 22:32] = 5.0
    dist_river[2:12, 22:32] = 800.0

    # Patch 5 (rows 22..32, cols 22..32): cropland, HAND=1m & dist=150m -> kept (floodplain).
    lc[22:32, 22:32] = LAND_CONTEXT_CROPLAND
    det[22:32, 22:32] = 42
    freq[22:32, 22:32] = 0.085
    first_dt[22:32, 22:32] = 20190101
    last_dt[22:32, 22:32] = 20250115

    # Patch 6 (rows 42..47, cols 2..7): upland roof artifact (HAND=15m, dist=2000m) -> dropped.
    lc[42:47, 2:7] = LAND_CONTEXT_SETTLEMENT
    det[42:47, 2:7] = 10
    freq[42:47, 2:7] = 0.02
    first_dt[42:47, 2:7] = 20200201
    last_dt[42:47, 2:7] = 20240201
    hand[42:47, 2:7] = 15.0
    dist_river[42:47, 2:7] = 2000.0
    rel_elev[42:47, 2:7] = 3.0

    def _write_tif(folder: Any, name: str, arr: Any, nodata: float | int) -> None:
        with rasterio.open(
            folder / name,
            "w",
            driver="GTiff",
            height=h,
            width=w,
            count=1,
            dtype=arr.dtype,
            crs="EPSG:32748",
            transform=transform,
            nodata=nodata,
        ) as dst:
            dst.write(arr, 1)

    _write_tif(n4_dir, "s1_obs_count_10m_32748.tif", obs, 0)
    _write_tif(n4_dir, "s1_detect_count_10m_32748.tif", det, 0)
    _write_tif(n4_dir, "s1_freq_ratio_10m_32748.tif", freq, -9999.0)
    _write_tif(n4_dir, "s1_first_detected_10m_32748.tif", first_dt, 0)
    _write_tif(n4_dir, "s1_last_detected_10m_32748.tif", last_dt, 0)
    _write_tif(n4_dir, "land_context_10m_32748.tif", lc, 0)

    _write_tif(n2_dir, "hand_merit_detection_90m_32748.tif", hand, -9999.0)
    _write_tif(n2_dir, "dem_fabdem_detection_30m_32748.tif", dem, -9999.0)
    _write_tif(n2_dir, "slope_deg_detection_30m_32748.tif", slope, -9999.0)
    _write_tif(n2_dir, "local_rel_elev_detection_30m_32748.tif", rel_elev, -9999.0)
    _write_tif(n2_dir, "dist_river_detection_30m_32748.tif", dist_river, -9999.0)

    # Write synthetic RTRW GPKG in EPSG:4326 covering Patch 1 (builtup) & Patch 2 (aquaculture).
    rtrw_gdf = gpd.GeoDataFrame(
        [
            {
                "zone_class": "builtup_rtrw",
                "geometry": box(x0 + 20, y0 - 70, x0 + 70, y0 - 20),
            },
            {
                "zone_class": "aquaculture",
                "geometry": box(x0 + 20, y0 - 170, x0 + 70, y0 - 120),
            },
        ],
        crs="EPSG:32748",
    ).to_crs(epsg=4326)
    rtrw_path = tmp_path / "rtrw.gpkg"
    rtrw_gdf.to_file(rtrw_path, layer="land_context", driver="GPKG")

    res = vectorize_hotspots_from_n4_cogs(
        n4_dir,
        n2_dir=n2_dir,
        rtrw_gpkg=rtrw_path,
        min_detections=5,
        min_freq_settlement=0.012,
        min_freq_cropland=0.070,
        min_freq_other=0.015,
        min_obs=10,
        adaptive_mmu=True,
        mmu_settlement_m2=1500.0,
        mmu_cropland_m2=5000.0,
        apply_e3_physical_guard=True,
        simplify_tolerance_m=5.0,
    )
    assert res.rtrw_mask_applied is True
    assert res.e3_guard_dropped_count == 2  # Patch 4 (non-floodplain crop) + Patch 6 (upland roof)
    assert res.kept_polygon_count == 2  # Patch 1 (builtup settlement) + Patch 5 (floodplain crop)

    sett_rows = res.gdf_wgs84[res.gdf_wgs84["frac_settlement"] >= 0.5]
    crop_rows = res.gdf_wgs84[res.gdf_wgs84["frac_cropland"] >= 0.5]
    assert len(sett_rows) == 1
    assert len(crop_rows) == 1
    assert float(sett_rows.iloc[0]["distance_to_river_min_m"]) == pytest.approx(150.0)

    # Validate using official village polygon matching (village covers both Patch 1 and Patch 5)
    vill_gdf = gpd.GeoDataFrame(
        [{"code": "IDN.TEST.001", "name": "Desa Uji", "geometry": box(x0, y0 - 600, x0 + 600, y0)}],
        crs="EPSG:32748",
    ).to_crs(epsg=4326)
    vill_path = tmp_path / "villages.gpkg"
    vill_gdf.to_file(vill_path, layer="adm4_villages", driver="GPKG")

    pt_sett = sett_rows.geometry.iloc[0].representative_point()
    pt_vill_far = (
        gpd.GeoSeries([box(x0 + 500, y0 - 550, x0 + 520, y0 - 530).centroid], crs="EPSG:32748")
        .to_crs(epsg=4326)
        .iloc[0]
    )
    bpbd_csv = tmp_path / "bpbd_vill.csv"
    bpbd_csv.write_text(
        "title,event_start,time_precision,location_precision,lon,lat,admin_code,verification_status\n"
        f"Survei,2026-07-02T00:00:00Z,unknown,exact,{pt_sett.x},{pt_sett.y},IDN.TEST.001,verified\n"
        f"Desa,2024-02-10T00:00:00Z,day,village,{pt_vill_far.x},{pt_vill_far.y},IDN.TEST.001,verified\n",
        encoding="utf-8",
    )
    val = validate_hotspots_against_bpbd(
        res.gdf_wgs84,
        bpbd_csv,
        admin_villages_gpkg=vill_path,
        n4_detect_count_raster=n4_dir / "s1_detect_count_10m_32748.tif",
        metric_epsg=32748,
    )
    assert val.corroboration_mode == "official_village_polygons"
    assert val.affected_village_polygon_count == 1
    assert val.evaluated_within_admin_boundary is True
    assert val.recall_precise == 1.0
    assert val.sar_detectable_precise_events == 1
    assert val.recall_sar_detectable == 1.0
    assert val.precision_settlement_mixed == 1.0
    assert val.cropland_fpr == 0.0
    assert val.meets_v1_validated_targets is True


def test_floodplain_corridor_mask_separates_periurban_river_and_midfield(tmp_path: Any) -> None:
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin

    from app.geoprocessing.gee.hotspot_vectorize import vectorize_hotspots_from_n4_cogs

    n4_dir = tmp_path / "n4_corr"
    n2_dir = tmp_path / "n2_corr"
    n4_dir.mkdir()
    n2_dir.mkdir()

    # 80x80 grid at 10 m resolution (800 m x 800 m)
    h, w = 80, 80
    transform = from_origin(750000.0, 9300000.0, 10.0, 10.0)
    obs = np.full((h, w), 500, dtype=np.uint16)
    det = np.zeros((h, w), dtype=np.uint16)
    freq = np.zeros((h, w), dtype=np.float32)
    first_dt = np.zeros((h, w), dtype=np.int32)
    last_dt = np.zeros((h, w), dtype=np.int32)
    lc = np.full((h, w), LAND_CONTEXT_CROPLAND, dtype=np.uint8)

    hand = np.full((h, w), 1.0, dtype=np.float32)
    dist = np.full((h, w), 500.0, dtype=np.float32)

    # Village cluster at rows 5..10, cols 5..10 (WorldCover settlement)
    lc[5:10, 5:10] = LAND_CONTEXT_SETTLEMENT
    # Peri-urban cropland right next to village (rows 10..20, cols 5..15 => 10,000 m²),
    # freq=0.030, HAND=1.0, dist=120m -> KEPT by peri-urban corridor!
    det[10:20, 5:15] = 15
    freq[10:20, 5:15] = 0.030
    first_dt[10:20, 5:15] = 20200225
    last_dt[10:20, 5:15] = 20250115
    dist[10:20, 5:15] = 120.0

    # Mid-field routine paddy far from village & river (rows 55..65, cols 55..65 => 10,000 m²),
    # freq=0.060, HAND=1.0, dist=500m -> DROPPED by midfield floor (0.10)!
    det[55:65, 55:65] = 30
    freq[55:65, 55:65] = 0.060
    first_dt[55:65, 55:65] = 20200225
    last_dt[55:65, 55:65] = 20250115

    def _wr(folder: Any, name: str, arr: Any, nd: float | int) -> None:
        with rasterio.open(
            folder / name,
            "w",
            driver="GTiff",
            height=h,
            width=w,
            count=1,
            dtype=arr.dtype,
            crs="EPSG:32748",
            transform=transform,
            nodata=nd,
        ) as dst:
            dst.write(arr, 1)

    _wr(n4_dir, "s1_obs_count_10m_32748.tif", obs, 0)
    _wr(n4_dir, "s1_detect_count_10m_32748.tif", det, 0)
    _wr(n4_dir, "s1_freq_ratio_10m_32748.tif", freq, -9999.0)
    _wr(n4_dir, "s1_first_detected_10m_32748.tif", first_dt, 0)
    _wr(n4_dir, "s1_last_detected_10m_32748.tif", last_dt, 0)
    _wr(n4_dir, "land_context_10m_32748.tif", lc, 0)
    _wr(n2_dir, "hand_merit_detection_90m_32748.tif", hand, -9999.0)
    _wr(n2_dir, "dist_river_detection_30m_32748.tif", dist, -9999.0)

    res = vectorize_hotspots_from_n4_cogs(
        n4_dir,
        n2_dir=n2_dir,
        min_detections=4,
        min_detections_cropland=10,
        min_freq_settlement=0.010,
        min_freq_cropland=0.025,
        min_freq_cropland_river=0.035,
        min_freq_cropland_midfield=0.100,
        min_freq_other=0.015,
        min_obs=10,
        adaptive_mmu=True,
        mmu_settlement_m2=1500.0,
        mmu_cropland_m2=10000.0,
        apply_floodplain_corridor_mask=True,
        simplify_tolerance_m=5.0,
    )
    assert res.kept_polygon_count == 1
    assert float(res.gdf_wgs84.iloc[0]["freq_ratio_mean"]) == pytest.approx(0.03, abs=0.005)


