"""Unit tests for FR-17 Tier C engine-agnostic hydrodynamic contracts and COG conversion."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID

import numpy as np
import pytest
import rasterio
from pydantic import ValidationError
from pyproj import Transformer
from rasterio.transform import from_origin
from rio_cogeo.cogeo import cog_validate

from app.geoprocessing.hydrodynamic.contract import (
    HydrodynamicScenarioManifest,
    load_scenario_manifest,
    write_scenario_manifest,
)
from app.geoprocessing.hydrodynamic.converter import (
    compute_depth_stats,
    convert_geotiff_to_scenario_cog,
    sha256_file,
    write_float32_cog,
)
from app.modules.scenarios.router import _sample_cog_point, compute_scenario_comparison
from app.modules.scenarios.schemas import (
    build_depth_tile_url,
    build_velocity_tile_url,
    calibration_disclaimer,
    classify_flood_hazard,
)


def _base_manifest_kwargs() -> dict[str, object]:
    return {
        "slug": "karawang-sfincs-feb2023-pilot",
        "title": "Simulasi Eksplorasi SFINCS 2D — Karawang (Feb 2023)",
        "region_code": "karawang",
        "engine_type": "sfincs",
        "engine_version": "deltares/sfincs-cpu:latest",
        "scenario_category": "exploratory_prototype",
        "calibration_status": "uncalibrated",
        "is_operational": False,
        "grid_resolution_m": 100.0,
        "crs_epsg": 32748,
        "vertical_datum": "EGM2008",
        "simulation_start": datetime(2023, 2, 24, 0, 0, tzinfo=UTC),
        "simulation_end": datetime(2023, 2, 26, 0, 0, tzinfo=UTC),
        "timestep_seconds": 3600,
        "assumptions": "FABDEM 30 m bare-earth + CHIRPS Feb 2023 + Manning uniform per kelas.",
        "limitations": "Belum terkalibrasi terhadap TMA/debit BBWS Citarum; non-operasional.",
        "max_depth_filename": "depth_max.tif",
        "max_depth_sha256": "a" * 64,
    }


def test_scenario_manifest_rejects_operational_when_uncalibrated() -> None:
    kwargs = _base_manifest_kwargs()
    kwargs["is_operational"] = True
    kwargs["calibration_status"] = "uncalibrated"
    with pytest.raises(ValidationError, match="is_operational"):
        HydrodynamicScenarioManifest(**kwargs)  # type: ignore[arg-type]


def test_scenario_manifest_rejects_public_prototype() -> None:
    kwargs = _base_manifest_kwargs()
    kwargs["prototype_source"] = True
    kwargs["visibility"] = "public"
    with pytest.raises(ValidationError, match="internal"):
        HydrodynamicScenarioManifest(**kwargs)  # type: ignore[arg-type]


def test_scenario_manifest_roundtrip(tmp_path: Path) -> None:
    mf = HydrodynamicScenarioManifest(**_base_manifest_kwargs())  # type: ignore[arg-type]
    out = write_scenario_manifest(mf, tmp_path / "manifest.json")
    loaded = load_scenario_manifest(out)
    assert loaded.slug == mf.slug
    assert loaded.engine_type == "sfincs"
    assert loaded.is_operational is False


def test_write_float32_cog_and_depth_stats(tmp_path: Path) -> None:
    arr = np.full((64, 64), -9999.0, dtype=np.float32)
    arr[10:20, 10:20] = 0.25  # 100 cells @ 100 m = 100 ha (>=0.10m)
    arr[20:25, 10:20] = 0.75  # 50 cells @ 100 m = 50 ha (>=0.50m)
    arr[25:27, 10:20] = 1.40  # 20 cells @ 100 m = 20 ha (>=1.00m)

    transform = from_origin(750000.0, 9300000.0, 100.0, 100.0)
    cog_path = write_float32_cog(arr, transform, "EPSG:32748", tmp_path / "depth_max.tif")

    ok, errors, _ = cog_validate(str(cog_path), quiet=True)
    assert ok is True, f"COG errors: {errors}"

    stats = compute_depth_stats(arr, pixel_area_m2=100.0 * 100.0, wet_threshold_m=0.05)
    assert stats.wet_cell_count == 170
    assert stats.max_depth_m == pytest.approx(1.4)
    assert stats.inundated_area_ha_gt_010m == pytest.approx(170.0)
    assert stats.inundated_area_ha_gt_050m == pytest.approx(70.0)
    assert stats.inundated_area_ha_gt_100m == pytest.approx(20.0)


def test_hecras_geotiff_conversion_masks_dry_cells_and_produces_strict_cog(tmp_path: Path) -> None:
    raw_tif = tmp_path / "hecras_depth_max.tif"
    data = np.zeros((40, 40), dtype=np.float32)
    data[0:5, 0:5] = 0.02  # below 0.05 m wet threshold -> masked
    data[10:20, 10:20] = 0.60  # wet 100 cells
    transform = from_origin(750000.0, 9300000.0, 30.0, 30.0)

    with rasterio.open(
        raw_tif,
        "w",
        driver="GTiff",
        height=40,
        width=40,
        count=1,
        dtype="float32",
        crs="EPSG:32748",
        transform=transform,
        nodata=-9999.0,
    ) as dst:
        dst.write(data, 1)

    out_cog = tmp_path / "depth_max.tif"
    stats, res_m = convert_geotiff_to_scenario_cog(raw_tif, out_cog, target_epsg=32748)
    assert stats is not None
    assert res_m == pytest.approx(30.0)
    assert stats.wet_cell_count == 100
    assert stats.max_depth_m == pytest.approx(0.6)
    assert len(sha256_file(out_cog)) == 64


def test_hazard_classification_and_disclaimers() -> None:
    assert classify_flood_hazard(None)[0] == "dry"
    assert classify_flood_hazard(0.03)[0] == "dry"
    assert classify_flood_hazard(0.15, 0.1)[0] == "low"
    assert classify_flood_hazard(0.45, 0.2)[0] == "moderate"
    assert classify_flood_hazard(0.95, 0.2)[0] == "high"
    assert classify_flood_hazard(1.75, 0.2)[0] == "extreme"
    # High velocity elevates shallow water via h*v product
    assert classify_flood_hazard(0.40, 2.6)[0] == "extreme"

    assert "BELUM TERKALIBRASI" in calibration_disclaimer("uncalibrated", False)
    assert "KALIBRASI PARSIAL" in calibration_disclaimer("partially_calibrated", False)
    assert "terkalibrasi" in calibration_disclaimer("calibrated_validated", True).lower()

    sample_id = UUID("11111111-2222-3333-4444-555555555555")
    assert f"/tiles/assets/{sample_id}/tiles/WebMercatorQuad/" in build_depth_tile_url(sample_id)
    assert "colormap_name=plasma" in build_velocity_tile_url(sample_id)


def test_sample_cog_point_reads_wet_dry_and_outside(tmp_path: Path) -> None:
    arr = np.full((20, 20), -9999.0, dtype=np.float32)
    arr[5:10, 5:10] = 0.84
    transform = from_origin(750000.0, 9305000.0, 100.0, 100.0)
    cog = write_float32_cog(arr, transform, "EPSG:32748", tmp_path / "sample.tif")

    to_wgs = Transformer.from_crs("EPSG:32748", "EPSG:4326", always_xy=True)
    # Center of cell (row=7, col=7) -> x=750750, y=9304250
    lon_wet, lat_wet = to_wgs.transform(750750.0, 9304250.0)
    lon_dry, lat_dry = to_wgs.transform(750150.0, 9304850.0)

    assert _sample_cog_point(cog, lon=lon_wet, lat=lat_wet) == pytest.approx(0.84, abs=1e-3)
    assert _sample_cog_point(cog, lon=lon_dry, lat=lat_dry) is None
    assert _sample_cog_point(cog, lon=100.0, lat=-1.0) is None


def test_compute_scenario_comparison_calculates_deltas_and_village_ranking() -> None:
    baseline = SimpleNamespace(
        slug="karawang-sfincs-feb2023-pilot",
        title="Kondisi Eksisting",
        summary_stats={
            "inundated_area_ha_gt_010m": 15000.0,
            "inundated_area_ha_gt_050m": 12000.0,
            "inundated_area_ha_gt_100m": 9000.0,
            "max_depth_m": 8.4,
        },
        boundary_conditions={
            "scs_cn_infiltration": {
                "mean_cn_grid": 81.8,
                "mean_smax_mm_grid": 57.6,
            }
        },
        village_impacts=[
            {
                "area_id": "v1",
                "village_code": "321501",
                "village_name": "Karangligar",
                "district_name": "Telukjambe Barat",
                "inundated_area_ha_gt_010m": 120.0,
                "inundated_area_ha_gt_050m": 80.0,
                "max_depth_m": 1.8,
                "peak_lon": 107.25,
                "peak_lat": -6.32,
            },
            {
                "area_id": "v2",
                "village_code": "321502",
                "village_name": "Sukamakmur",
                "district_name": "Telukjambe Timur",
                "inundated_area_ha_gt_010m": 50.0,
                "inundated_area_ha_gt_050m": 20.0,
                "max_depth_m": 0.9,
                "peak_lon": 107.26,
                "peak_lat": -6.31,
            },
        ],
    )
    target = SimpleNamespace(
        slug="karawang-sfincs-feb2023-rtrw2025",
        title="Alih Fungsi Lahan RTRW 2025",
        summary_stats={
            "inundated_area_ha_gt_010m": 16500.0,
            "inundated_area_ha_gt_050m": 13200.0,
            "inundated_area_ha_gt_100m": 9900.0,
            "max_depth_m": 8.65,
        },
        boundary_conditions={
            "scs_cn_infiltration": {
                "mean_cn_grid": 84.5,
                "mean_smax_mm_grid": 48.4,
                "landuse_change_summary": {"converted_to_builtup_ha": 40473.7},
            }
        },
        village_impacts=[
            {
                "area_id": "v1",
                "village_code": "321501",
                "village_name": "Karangligar",
                "district_name": "Telukjambe Barat",
                "inundated_area_ha_gt_010m": 135.0,
                "inundated_area_ha_gt_050m": 95.0,
                "max_depth_m": 2.05,
                "peak_lon": 107.25,
                "peak_lat": -6.32,
            },
            {
                "area_id": "v2",
                "village_code": "321502",
                "village_name": "Sukamakmur",
                "district_name": "Telukjambe Timur",
                "inundated_area_ha_gt_010m": 92.0,
                "inundated_area_ha_gt_050m": 44.0,
                "max_depth_m": 1.25,
                "peak_lon": 107.26,
                "peak_lat": -6.31,
            },
        ],
    )

    out = compute_scenario_comparison(baseline, target)  # type: ignore[arg-type]
    assert out.delta_area_ha_gt_010m == pytest.approx(1500.0)
    assert out.delta_area_pct_gt_010m == pytest.approx(10.0)
    assert out.delta_mean_cn == pytest.approx(2.7)
    assert out.villages_increased_count == 2
    # Sukamakmur (+42 ha) must rank ahead of Karangligar (+15 ha)
    assert out.villages[0].village_name == "Sukamakmur"
    assert out.villages[0].delta_area_ha_gt_010m == pytest.approx(42.0)
    assert out.landuse_change_summary["converted_to_builtup_ha"] == pytest.approx(40473.7)
