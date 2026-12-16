"""Unit tests for metric terrain derivatives and COG validation using synthetic DEMs."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from rasterio.crs import CRS
from rasterio.transform import from_origin

from app.geoprocessing.raster.cog import write_cog
from app.geoprocessing.raster.terrain import (
    compute_hillshade,
    compute_local_relative_elevation,
    compute_slope_degrees,
    generate_terrain_derivatives_from_dem,
)


def test_slope_exact_45_degree_ramp() -> None:
    # Planar ramp increasing 30 m per 30 m pixel along X -> exact 45 deg slope everywhere interior
    yy, xx = np.mgrid[0:20, 0:20].astype(np.float64)
    dem = xx * 30.0
    slope = compute_slope_degrees(dem, dx=30.0, dy=30.0)
    interior = slope[2:-2, 2:-2]
    assert np.allclose(interior, 45.0, atol=1e-4)


def test_local_relative_elevation_detects_depression() -> None:
    dem = np.full((60, 60), 10.0, dtype=np.float64)
    # Create a 5 m depression at the center
    dem[28:33, 28:33] = 5.0
    rel = compute_local_relative_elevation(dem, pixel_size_m=30.0, radius_m=150.0)
    assert float(rel[30, 30]) < -3.0
    assert abs(float(rel[5, 5])) < 1e-4


def test_hillshade_valid_range_and_nodata() -> None:
    dem = np.full((15, 15), 10.0, dtype=np.float64)
    dem[0, 0] = np.nan
    hs = compute_hillshade(dem, dx=30.0, dy=30.0)
    assert hs.dtype == np.uint8
    assert hs[0, 0] == 0
    assert 1 <= int(hs[7, 7]) <= 255


def test_generate_terrain_derivatives_produces_valid_cogs(tmp_path: Path) -> None:
    yy, xx = np.mgrid[0:64, 0:64].astype(np.float32)
    dem = 10.0 + 0.3 * xx + 0.1 * yy
    dem[30:35, 30:35] = 4.0  # local depression
    dem[0:4, 0:4] = -9999.0  # nodata corner

    transform = from_origin(730000.0, 9340000.0, 30.0, 30.0)
    dem_path = tmp_path / "dem.tif"
    res = write_cog(
        dem,
        output_path=dem_path,
        transform=transform,
        crs=CRS.from_epsg(32748),
        nodata=-9999.0,
    )
    assert res.is_valid is True
    assert res.crs_epsg == 32748

    summaries = generate_terrain_derivatives_from_dem(
        dem_path,
        slope_path=tmp_path / "slope.tif",
        hillshade_path=tmp_path / "hillshade.tif",
        local_rel_elev_path=tmp_path / "rel.tif",
        local_relief_radius_m=180.0,
    )
    for key, summary in summaries.items():
        assert summary.validation.is_valid is True, f"{key} failed COG validation"
        assert summary.validation.crs_epsg == 32748
        assert summary.valid_pixel_ratio > 0.9

    assert summaries["local_rel_elev"].min_value < -3.0


def test_generate_terrain_rejects_geographic_crs(tmp_path: Path) -> None:
    dem = np.ones((16, 16), dtype=np.float32) * 10.0
    dem_path = tmp_path / "dem_4326.tif"
    write_cog(
        dem,
        output_path=dem_path,
        transform=from_origin(107.0, -6.0, 0.0003, 0.0003),
        crs=CRS.from_epsg(4326),
        nodata=-9999.0,
    )
    with pytest.raises(ValueError, match="projected metric CRS"):
        generate_terrain_derivatives_from_dem(
            dem_path,
            slope_path=tmp_path / "s.tif",
            hillshade_path=tmp_path / "h.tif",
            local_rel_elev_path=tmp_path / "r.tif",
        )
