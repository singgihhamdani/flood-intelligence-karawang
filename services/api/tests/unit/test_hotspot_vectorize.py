"""Unit tests for fast N4 COG -> N5 hotspot polygon vectorization."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from app.geoprocessing.gee.hotspot_vectorize import vectorize_hotspots_from_n4_cogs
from app.geoprocessing.gee.sentinel1 import (
    LAND_CONTEXT_CROPLAND,
    LAND_CONTEXT_OTHER,
    LAND_CONTEXT_SETTLEMENT,
)


def _write_tif(
    path: Path,
    arr: np.ndarray[Any, Any],
    *,
    pixel_size: float = 20.0,
    nodata: float | None = None,
) -> None:
    transform = from_origin(750_000.0, 9_305_000.0, pixel_size, pixel_size)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=arr.shape[0],
        width=arr.shape[1],
        count=1,
        dtype=arr.dtype,
        crs="EPSG:32748",
        transform=transform,
        nodata=nodata,
    ) as dst:
        dst.write(arr, 1)


def test_vectorize_hotspots_filters_mmu_and_computes_exact_zonal_stats(tmp_path: Path) -> None:
    n4_dir = tmp_path / "n4"
    n2_dir = tmp_path / "n2"
    n4_dir.mkdir()
    n2_dir.mkdir()

    h, w = 24, 24  # 20 m pixels -> 400 m2 per pixel
    obs = np.full((h, w), 40, dtype=np.uint16)
    det = np.zeros((h, w), dtype=np.uint16)
    freq = np.full((h, w), np.nan, dtype=np.float32)  # NaN outside valid area (GEE pattern)
    freq[2:22, 2:22] = 0.0
    first_dt = np.zeros((h, w), dtype=np.int32)
    last_dt = np.zeros((h, w), dtype=np.int32)
    lc = np.full((h, w), LAND_CONTEXT_OTHER, dtype=np.uint8)

    # Cluster A: 4x4 pixels = 16 pixels = 6,400 m2 (>= 5,000 m2 MMU) -> MUST BE KEPT
    det[4:8, 4:8] = 6
    det[5, 5] = 8
    freq[4:8, 4:8] = det[4:8, 4:8].astype(np.float32) / 40.0
    first_dt[4:8, 4:8] = 20240210
    first_dt[5, 5] = 20240115
    last_dt[4:8, 4:8] = 20250305
    last_dt[6, 6] = 20260120
    # Half settlement (8 px), half cropland (8 px)
    lc[4:6, 4:8] = LAND_CONTEXT_SETTLEMENT
    lc[6:8, 4:8] = LAND_CONTEXT_CROPLAND

    # Cluster B: 2x2 pixels = 4 pixels = 1,600 m2 (< 5,000 m2 MMU) -> MUST BE SIEVED OUT
    det[16:18, 16:18] = 5
    freq[16:18, 16:18] = 5.0 / 40.0
    first_dt[16:18, 16:18] = 20240301
    last_dt[16:18, 16:18] = 20250301

    _write_tif(n4_dir / "s1_obs_count_20m_32748.tif", obs, nodata=0)
    _write_tif(n4_dir / "s1_detect_count_20m_32748.tif", det, nodata=0)
    _write_tif(n4_dir / "s1_freq_ratio_20m_32748.tif", freq, nodata=-9999.0)
    _write_tif(n4_dir / "s1_first_detected_20m_32748.tif", first_dt, nodata=0)
    _write_tif(n4_dir / "s1_last_detected_20m_32748.tif", last_dt, nodata=0)
    _write_tif(n4_dir / "land_context_20m_32748.tif", lc, nodata=0)

    # Synthetic N2 E3 rasters (DEM=12.5 m, Slope=1.2 deg, HAND=1.8 m)
    _write_tif(
        n2_dir / "dem_glo30_detection_30m_32748.tif",
        np.full((16, 16), 12.5, dtype=np.float32),
        pixel_size=30.0,
        nodata=-9999.0,
    )
    _write_tif(
        n2_dir / "slope_deg_detection_30m_32748.tif",
        np.full((16, 16), 1.2, dtype=np.float32),
        pixel_size=30.0,
        nodata=-9999.0,
    )
    _write_tif(
        n2_dir / "hand_merit_detection_90m_32748.tif",
        np.full((6, 6), 1.8, dtype=np.float32),
        pixel_size=90.0,
        nodata=-9999.0,
    )

    res = vectorize_hotspots_from_n4_cogs(
        n4_dir,
        n2_dir=n2_dir,
        min_detections=3,
        min_frequency=0.05,
        min_obs=10,
        min_mapping_unit_m2=5000.0,
    )

    assert res.candidate_pixel_count == 20
    assert res.raw_polygon_count == 2
    assert res.kept_polygon_count == 1
    assert res.total_area_ha == pytest.approx(0.64)
    assert len(res.used_n2_rasters) == 3

    row = res.gdf_wgs84.iloc[0]
    assert res.gdf_wgs84.crs is not None
    assert res.gdf_wgs84.crs.to_epsg() == 4326
    assert row["area_m2"] == pytest.approx(6400.0, abs=1.0)
    assert row["obs_count_mean"] == pytest.approx(40.0)
    assert row["detect_count_max"] == 8
    assert row["detect_count_mean"] == pytest.approx((15 * 6 + 8) / 16, abs=0.02)
    assert row["freq_ratio_mean"] == pytest.approx(((15 * 6 + 8) / 16) / 40.0, abs=0.001)
    assert row["first_detected_yyyymmdd"] == 20240115
    assert row["last_detected_yyyymmdd"] == 20260120
    assert row["frac_settlement"] == pytest.approx(0.5)
    assert row["frac_cropland"] == pytest.approx(0.5)
    assert row["frac_aquaculture"] == pytest.approx(0.0)
    assert row["dem_mean_m"] == pytest.approx(12.5, abs=0.05)
    assert row["slope_mean_deg"] == pytest.approx(1.2, abs=0.05)
    assert row["hand_mean_m"] == pytest.approx(1.8, abs=0.05)


def test_vectorize_hotspots_raises_when_required_n4_files_missing(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="s1_obs_count_20m_32748.tif"):
        vectorize_hotspots_from_n4_cogs(tmp_path)
