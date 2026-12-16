"""Local metric DEM terrain derivatives (slope, hillshade, local relative elevation)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from numpy.typing import NDArray
from rasterio.features import rasterize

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


def compute_exact_euclidean_distance(
    feature_mask: NDArray[np.bool_],
    dx: float,
    dy: float,
    *,
    valid_mask: NDArray[np.bool_] | None = None,
) -> NDArray[np.float32]:
    """Compute exact 2D Euclidean distance (meters) to nearest True cell in `feature_mask`.

    Uses a two-pass separable algorithm (exact 1D horizontal sweep + exact vertical
    distance minimization with provable early termination) supporting anisotropic dx/dy
    with zero external dependencies beyond NumPy.
    """
    if feature_mask.ndim != 2:
        raise ValueError(f"feature_mask must be 2D, got shape {feature_mask.shape}")
    if dx <= 0 or dy <= 0:
        raise ValueError(f"Pixel sizes dx={dx}, dy={dy} must be positive.")
    if not np.any(feature_mask):
        raise ValueError("feature_mask contains no True cells; cannot compute distance.")

    h, w = feature_mask.shape
    inf = np.float64(np.inf)

    # Pass 1: exact 1D horizontal distance (in pixel columns) along every row simultaneously.
    dist_x = np.where(feature_mask, 0.0, inf)
    for col in range(1, w):
        dist_x[:, col] = np.minimum(dist_x[:, col], dist_x[:, col - 1] + 1.0)
    for col in range(w - 2, -1, -1):
        dist_x[:, col] = np.minimum(dist_x[:, col], dist_x[:, col + 1] + 1.0)

    # Squared horizontal distance in m^2 for each (row, col).
    row_sq = (dist_x * dx) ** 2
    best_sq = row_sq.copy()

    # Pass 2: exact vertical minimization across row offsets k = 1..h-1 with early exit.
    check_mask = valid_mask if valid_mask is not None else np.ones((h, w), dtype=np.bool_)
    has_valid = bool(np.any(check_mask))

    for k in range(1, h):
        dy_sq = (k * dy) ** 2
        if has_valid:
            current_max = float(np.max(best_sq[check_mask]))
            if np.isfinite(current_max) and dy_sq >= current_max:
                break
        best_sq[k:, :] = np.minimum(best_sq[k:, :], row_sq[:-k, :] + dy_sq)
        best_sq[:-k, :] = np.minimum(best_sq[:-k, :], row_sq[k:, :] + dy_sq)

    dist_m = np.sqrt(best_sq)
    if valid_mask is not None:
        return np.where(valid_mask & np.isfinite(dist_m), dist_m, np.nan).astype(np.float32)
    return dist_m.astype(np.float32)


def generate_distance_to_river_cog(
    dem_path: Path,
    rivers_path: Path,
    *,
    output_path: Path,
    rivers_layer: str | None = None,
    nodata_float: float = -9999.0,
) -> TerrainDerivativeSummary:
    """Rasterize river geometries onto the metric DEM grid and write distance-to-river COG."""
    with rasterio.open(dem_path) as src:
        if src.crs is None or not src.crs.is_projected:
            raise ValueError(
                f"Reference DEM {dem_path} must use a projected metric CRS (got {src.crs})."
            )
        raw = src.read(1).astype(np.float64)
        nodata_in = src.nodata
        if nodata_in is not None and np.isfinite(float(nodata_in)):
            raw = np.where(raw == float(nodata_in), np.nan, raw)
        valid_mask = np.isfinite(raw)
        transform = src.transform
        crs = src.crs
        height, width = src.height, src.width
        dx = abs(float(transform.a))
        dy = abs(float(transform.e))

    rivers_gdf = (
        gpd.read_file(rivers_path, layer=rivers_layer)
        if rivers_layer
        else gpd.read_file(rivers_path)
    )
    if rivers_gdf.crs is None:
        raise ValueError(f"Rivers vector file {rivers_path} has no CRS (ADR-006).")
    if len(rivers_gdf) == 0:
        raise ValueError(f"Rivers vector file {rivers_path} is empty.")

    rivers_metric = rivers_gdf.to_crs(crs)
    geoms = [geom for geom in rivers_metric.geometry if geom is not None and not geom.is_empty]
    if not geoms:
        raise ValueError("No non-empty river geometries available for rasterization.")

    burned = rasterize(
        ((geom, 1) for geom in geoms),
        out_shape=(height, width),
        transform=transform,
        fill=0,
        all_touched=True,
        dtype=np.uint8,
    )
    river_mask = burned > 0
    if not np.any(river_mask):
        raise ValueError("No river geometries intersect the reference DEM grid.")

    dist_arr = compute_exact_euclidean_distance(river_mask, dx=dx, dy=dy, valid_mask=valid_mask)
    dist_out = np.where(np.isfinite(dist_arr), dist_arr, nodata_float).astype(np.float32)
    validation = write_cog(
        dist_out,
        output_path=output_path,
        transform=transform,
        crs=crs,
        nodata=nodata_float,
        band_description="dist_river_m",
    )

    valid_vals = dist_arr[np.isfinite(dist_arr)].astype(np.float64)
    ratio = float(valid_vals.size / dist_arr.size)
    return TerrainDerivativeSummary(
        output_path=output_path,
        validation=validation,
        valid_pixel_ratio=round(ratio, 4),
        min_value=round(float(valid_vals.min()), 4) if valid_vals.size else 0.0,
        median_value=round(float(np.median(valid_vals)), 4) if valid_vals.size else 0.0,
        max_value=round(float(valid_vals.max()), 4) if valid_vals.size else 0.0,
    )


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
