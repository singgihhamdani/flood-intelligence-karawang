"""Local metric DEM terrain derivatives (slope, hillshade, local relative elevation)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import rasterio
from numpy.typing import NDArray

from app.geoprocessing.raster.cog import CogValidationResult, write_cog


@dataclass(frozen=True)
class TerrainDerivativeSummary:
    """Stats and validation result for a computed terrain COG."""

    output_path: Path
    validation: CogValidationResult
    valid_pixel_ratio: float
    min_value: float
    median_value: float
    max_value: float


def compute_horn_gradients(
    dem: NDArray[np.float64],
    dx: float,
    dy: float,
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """Compute dz/dx and dz/dy using Horn's 3x3 weighted finite-difference kernel.

    Matches GDAL `gdaldem` and QGIS terrain algorithms on projected metric grids.
    Edge pixels and pixels bordering NaN inherit NaN so invalid edges never create spikes.
    """
    padded = np.pad(dem, pad_width=1, mode="edge")
    z_nw = padded[:-2, :-2]
    z_n = padded[:-2, 1:-1]
    z_ne = padded[:-2, 2:]
    z_w = padded[1:-1, :-2]
    z_e = padded[1:-1, 2:]
    z_sw = padded[2:, :-2]
    z_s = padded[2:, 1:-1]
    z_se = padded[2:, 2:]

    dz_dx = ((z_ne + 2.0 * z_e + z_se) - (z_nw + 2.0 * z_w + z_sw)) / (8.0 * dx)
    dz_dy = ((z_sw + 2.0 * z_s + z_se) - (z_nw + 2.0 * z_n + z_ne)) / (8.0 * dy)
    return dz_dx, dz_dy


def compute_slope_degrees(dem: NDArray[np.float64], dx: float, dy: float) -> NDArray[np.float32]:
    """Compute terrain slope in degrees from a metric DEM array (NaN for nodata)."""
    dz_dx, dz_dy = compute_horn_gradients(dem, dx, dy)
    slope_rad = np.arctan(np.hypot(dz_dx, dz_dy))
    slope_deg = np.degrees(slope_rad)
    valid = np.isfinite(dem) & np.isfinite(slope_deg)
    return np.where(valid, slope_deg, np.nan).astype(np.float32)


def compute_hillshade(
    dem: NDArray[np.float64],
    dx: float,
    dy: float,
    *,
    azimuth_deg: float = 315.0,
    altitude_deg: float = 45.0,
) -> NDArray[np.uint8]:
    """Compute uint8 hillshade (1..255 valid, 0 nodata) matching standard cartographic relief."""
    dz_dx, dz_dy = compute_horn_gradients(dem, dx, dy)
    slope_rad = np.arctan(np.hypot(dz_dx, dz_dy))
    aspect_rad = np.arctan2(dz_dy, -dz_dx)

    zenith_rad = np.radians(90.0 - altitude_deg)
    azimuth_math_rad = np.radians(360.0 - azimuth_deg + 90.0)

    shaded = np.cos(zenith_rad) * np.cos(slope_rad) + np.sin(zenith_rad) * np.sin(
        slope_rad
    ) * np.cos(azimuth_math_rad - aspect_rad)
    scaled = np.clip(np.rint(254.0 * np.clip(shaded, 0.0, 1.0)) + 1.0, 1.0, 255.0)
    valid = np.isfinite(dem) & np.isfinite(shaded)
    return np.where(valid, scaled, 0.0).astype(np.uint8)


def _fft_convolve_same(
    image: NDArray[np.float64],
    kernel: NDArray[np.float64],
) -> NDArray[np.float64]:
    """Exact 2D linear convolution returning array of `image.shape` using numpy rfft2."""
    h, w = image.shape
    kh, kw = kernel.shape
    fh = int(2 ** np.ceil(np.log2(h + kh - 1)))
    fw = int(2 ** np.ceil(np.log2(w + kw - 1)))

    conv = np.fft.irfft2(
        np.fft.rfft2(image, s=(fh, fw)) * np.fft.rfft2(kernel, s=(fh, fw)),
        s=(fh, fw),
    )
    pad_y = kh // 2
    pad_x = kw // 2
    result: NDArray[np.float64] = conv[pad_y : pad_y + h, pad_x : pad_x + w]
    return result


def compute_local_relative_elevation(
    dem: NDArray[np.float64],
    pixel_size_m: float,
    *,
    radius_m: float = 500.0,
) -> NDArray[np.float32]:
    """Compute DEM minus circular focal mean (negative = local depression / cekungan)."""
    radius_px = max(1, round(radius_m / pixel_size_m))
    yy, xx = np.ogrid[-radius_px : radius_px + 1, -radius_px : radius_px + 1]
    disk = ((xx * xx + yy * yy) <= radius_px * radius_px).astype(np.float64)

    valid = np.isfinite(dem)
    values_zeroed = np.where(valid, dem, 0.0)
    mask_float = valid.astype(np.float64)

    sum_z = _fft_convolve_same(values_zeroed, disk)
    count_valid = _fft_convolve_same(mask_float, disk)

    focal_mean = np.where(valid & (count_valid > 0.5), sum_z / np.maximum(count_valid, 1.0), np.nan)
    rel_elev = dem - focal_mean
    return np.where(valid & np.isfinite(rel_elev), rel_elev, np.nan).astype(np.float32)


def generate_terrain_derivatives_from_dem(
    dem_path: Path,
    *,
    slope_path: Path,
    hillshade_path: Path,
    local_rel_elev_path: Path,
    local_relief_radius_m: float = 500.0,
    nodata_float: float = -9999.0,
) -> dict[str, TerrainDerivativeSummary]:
    """Compute and write validated COGs for slope, hillshade, and local relative elevation."""
    with rasterio.open(dem_path) as src:
        if src.crs is None or not src.crs.is_projected:
            raise ValueError(
                f"DEM {dem_path} must use a projected metric CRS (got {src.crs}); "
                "refusing to compute metric slope/relief on geographic degrees."
            )
        raw = src.read(1).astype(np.float64)
        nodata_in = src.nodata
        if nodata_in is not None:
            raw = np.where(raw == nodata_in, np.nan, raw)
        transform = src.transform
        crs = src.crs
        dx = abs(float(transform.a))
        dy = abs(float(transform.e))

    pixel_size_m = 0.5 * (dx + dy)

    slope_arr = compute_slope_degrees(raw, dx, dy)
    slope_out = np.where(np.isfinite(slope_arr), slope_arr, nodata_float).astype(np.float32)
    slope_val = write_cog(
        slope_out,
        output_path=slope_path,
        transform=transform,
        crs=crs,
        nodata=nodata_float,
        band_description="slope_deg",
    )

    hs_arr = compute_hillshade(raw, dx, dy)
    hs_val = write_cog(
        hs_arr,
        output_path=hillshade_path,
        transform=transform,
        crs=crs,
        nodata=0,
        band_description="hillshade",
    )

    rel_arr = compute_local_relative_elevation(raw, pixel_size_m, radius_m=local_relief_radius_m)
    rel_out = np.where(np.isfinite(rel_arr), rel_arr, nodata_float).astype(np.float32)
    rel_val = write_cog(
        rel_out,
        output_path=local_rel_elev_path,
        transform=transform,
        crs=crs,
        nodata=nodata_float,
        band_description="local_rel_elev_m",
    )

    def _summarize(
        path: Path,
        val: CogValidationResult,
        arr: NDArray[np.float32] | NDArray[np.uint8],
        is_uint8: bool = False,
    ) -> TerrainDerivativeSummary:
        valid_vals = (
            arr[arr > 0].astype(np.float64)
            if is_uint8
            else arr[np.isfinite(arr)].astype(np.float64)
        )
        ratio = float(valid_vals.size / arr.size)
        return TerrainDerivativeSummary(
            output_path=path,
            validation=val,
            valid_pixel_ratio=round(ratio, 4),
            min_value=round(float(valid_vals.min()), 4) if valid_vals.size else 0.0,
            median_value=round(float(np.median(valid_vals)), 4) if valid_vals.size else 0.0,
            max_value=round(float(valid_vals.max()), 4) if valid_vals.size else 0.0,
        )

    return {
        "slope": _summarize(slope_path, slope_val, slope_arr),
        "hillshade": _summarize(hillshade_path, hs_val, hs_arr, is_uint8=True),
        "local_rel_elev": _summarize(local_rel_elev_path, rel_val, rel_arr),
    }
