"""Fast local/Colab hotspot polygon vectorization directly from completed N4 & N2 COGs.

Avoids Google Earth Engine `User memory limit exceeded` errors when running `reduceToVectors`
+ multi-band `reduceRegions` on top of a 9-year Sentinel-1 collection graph. Reads the
already-exported 20 m EPSG:32748 N4 COGs (and optional N2 DEM/Slope/HAND COGs), polygonizes
8-connected candidate regions >= MMU (5,000 m²), and computes exact vectorized zonal stats.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import rasterio
from numpy.typing import NDArray
from rasterio.features import rasterize, shapes
from rasterio.warp import Resampling, reproject
from shapely.geometry import shape as shapely_shape
from shapely.validation import make_valid

from app.geoprocessing.gee.sentinel1 import (
    LAND_CONTEXT_AQUACULTURE_WATER,
    LAND_CONTEXT_CROPLAND,
    LAND_CONTEXT_OTHER,
    LAND_CONTEXT_SETTLEMENT,
)


@dataclass(frozen=True)
class HotspotVectorizeResult:
    """Output GeoDataFrame (EPSG:4326) and summary stats from N4 COG vectorization."""

    gdf_wgs84: gpd.GeoDataFrame
    candidate_pixel_count: int
    raw_polygon_count: int
    kept_polygon_count: int
    total_area_ha: float
    used_n2_rasters: list[str]


def _read_single_band(path: Path) -> tuple[NDArray[Any], Any, Any, Any]:
    with rasterio.open(path) as src:
        arr = src.read(1)
        return arr, src.transform, src.crs, src.nodata


def _warp_optional_raster(
    raster_path: Path | None,
    *,
    dst_shape: tuple[int, int],
    dst_transform: Any,
    dst_crs: Any,
) -> NDArray[np.float32] | None:
    """Reproject an optional N2 COG (e.g. 30 m DEM/Slope or 90 m HAND) onto the N4 20 m grid."""
    if raster_path is None or not raster_path.is_file():
        return None
    dst = np.full(dst_shape, np.nan, dtype=np.float32)
    with rasterio.open(raster_path) as src:
        src_arr = src.read(1).astype(np.float32, copy=False)
        src_nodata = src.nodata
        if src_nodata is not None and np.isfinite(src_nodata):
            src_arr = np.where(src_arr == float(src_nodata), np.nan, src_arr)
        reproject(
            source=src_arr,
            destination=dst,
            src_transform=src.transform,
            src_crs=src.crs,
            src_nodata=np.nan,
            dst_transform=dst_transform,
            dst_crs=dst_crs,
            dst_nodata=np.nan,
            resampling=Resampling.bilinear,
        )
    return dst


def _zonal_mean(
    labels: NDArray[np.int32],
    values: NDArray[Any],
    num_zones: int,
    *,
    nodata: float | None = None,
) -> NDArray[np.float64]:
    flat_lbl = labels.ravel()
    flat_val = values.ravel().astype(np.float64, copy=False)
    ok = (flat_lbl > 0) & np.isfinite(flat_val)
    if nodata is not None and np.isfinite(nodata):
        ok &= flat_val != float(nodata)
    counts = np.bincount(flat_lbl[ok], minlength=num_zones + 1)[1:]
    sums = np.bincount(flat_lbl[ok], weights=flat_val[ok], minlength=num_zones + 1)[1:]
    out = np.full(num_zones, np.nan, dtype=np.float64)
    has_data = counts > 0
    out[has_data] = sums[has_data] / counts[has_data]
    return out


def _opt_float(val: float, digits: int = 4) -> float | None:
    if not np.isfinite(val):
        return None
    return round(float(val), digits)


def vectorize_hotspots_from_n4_cogs(
    n4_dir: Path,
    *,
    n2_dir: Path | None = None,
    min_detections: int = 3,
    min_frequency: float = 0.05,
    min_obs: int = 10,
    min_mapping_unit_m2: float = 5000.0,
) -> HotspotVectorizeResult:
    """Vectorize candidate inundation hotspot polygons from completed N4 (and optional N2) COGs.

    Returns a GeoDataFrame in EPSG:4326 with the exact schema expected by N6, N7, and P4:
      area_m2, obs_count_mean, detect_count_mean, detect_count_max, freq_ratio_mean,
      first_detected_yyyymmdd, last_detected_yyyymmdd, frac_settlement, frac_cropland,
      frac_aquaculture, frac_other, hand_mean_m, dem_mean_m, slope_mean_deg.
    """
    required_files = {
        "obs_count": n4_dir / "s1_obs_count_20m_32748.tif",
        "detect_count": n4_dir / "s1_detect_count_20m_32748.tif",
        "freq_ratio": n4_dir / "s1_freq_ratio_20m_32748.tif",
        "first_date": n4_dir / "s1_first_detected_20m_32748.tif",
        "last_date": n4_dir / "s1_last_detected_20m_32748.tif",
        "land_context": n4_dir / "land_context_20m_32748.tif",
    }
    missing = [str(p) for p in required_files.values() if not p.is_file()]
    if missing:
        raise FileNotFoundError(
            "Berkas N4 belum lengkap untuk vektorisasi N5: " + ", ".join(missing)
        )

    obs_arr, transform, crs, obs_nodata = _read_single_band(required_files["obs_count"])
    det_arr, _, _, det_nodata = _read_single_band(required_files["detect_count"])
    freq_arr, _, _, freq_nodata = _read_single_band(required_files["freq_ratio"])
    first_arr, _, _, _ = _read_single_band(required_files["first_date"])
    last_arr, _, _, _ = _read_single_band(required_files["last_date"])
    lc_arr, _, _, _ = _read_single_band(required_files["land_context"])

    expected_shape = obs_arr.shape
    for key, arr in (
        ("detect_count", det_arr),
        ("freq_ratio", freq_arr),
        ("first_date", first_arr),
        ("last_date", last_arr),
        ("land_context", lc_arr),
    ):
        if arr.shape != expected_shape:
            raise ValueError(
                f"Dimensi raster N4 tidak seragam: {key}={arr.shape} vs obs_count={expected_shape}"
            )

    freq_f = freq_arr.astype(np.float64, copy=False)
    valid_freq = np.isfinite(freq_f)
    if freq_nodata is not None and np.isfinite(freq_nodata):
        valid_freq &= freq_f != float(freq_nodata)

    candidate_mask = (
        valid_freq & (det_arr >= min_detections) & (freq_f >= min_frequency) & (obs_arr >= min_obs)
    )
    candidate_pixels = int(candidate_mask.sum())

    columns = [
        "area_m2",
        "obs_count_mean",
        "detect_count_mean",
        "detect_count_max",
        "freq_ratio_mean",
        "first_detected_yyyymmdd",
        "last_detected_yyyymmdd",
        "frac_settlement",
        "frac_cropland",
        "frac_aquaculture",
        "frac_other",
        "hand_mean_m",
        "dem_mean_m",
        "slope_mean_deg",
        "geometry",
    ]

    if candidate_pixels == 0:
        empty_gdf = gpd.GeoDataFrame(columns=columns, geometry="geometry", crs="EPSG:4326")
        return HotspotVectorizeResult(
            gdf_wgs84=empty_gdf,
            candidate_pixel_count=0,
            raw_polygon_count=0,
            kept_polygon_count=0,
            total_area_ha=0.0,
            used_n2_rasters=[],
        )

    # Polygonize 8-connected components directly in metric CRS (EPSG:32748) via GDAL C++ engine.
    mask_u8 = candidate_mask.astype(np.uint8)
    kept_geoms: list[Any] = []
    kept_areas: list[float] = []
    raw_count = 0
    for geom_dict, val in shapes(mask_u8, mask=mask_u8, connectivity=8, transform=transform):
        if int(val) != 1:
            continue
        raw_count += 1
        poly = shapely_shape(geom_dict)
        if not poly.is_valid:
            poly = make_valid(poly)
        area_m2 = float(poly.area)
        if area_m2 >= min_mapping_unit_m2:
            kept_geoms.append(poly)
            kept_areas.append(area_m2)

    kept_count = len(kept_geoms)
    if kept_count == 0:
        empty_gdf = gpd.GeoDataFrame(columns=columns, geometry="geometry", crs="EPSG:4326")
        return HotspotVectorizeResult(
            gdf_wgs84=empty_gdf,
            candidate_pixel_count=candidate_pixels,
            raw_polygon_count=raw_count,
            kept_polygon_count=0,
            total_area_ha=0.0,
            used_n2_rasters=[],
        )

    # Rasterize kept polygons once into integer zone IDs 1..K for O(N) vectorized zonal stats.
    labels = rasterize(
        [(geom, idx) for idx, geom in enumerate(kept_geoms, start=1)],
        out_shape=expected_shape,
        transform=transform,
        fill=0,
        dtype="int32",
    )

    obs_mean = _zonal_mean(labels, obs_arr, kept_count, nodata=obs_nodata)
    det_mean = _zonal_mean(labels, det_arr, kept_count, nodata=det_nodata)
    freq_mean = _zonal_mean(labels, freq_f, kept_count, nodata=freq_nodata)

    flat_lbl = labels.ravel()
    in_zone = flat_lbl > 0

    det_max = np.zeros(kept_count + 1, dtype=np.int64)
    np.maximum.at(det_max, flat_lbl[in_zone], det_arr.ravel()[in_zone].astype(np.int64))
    det_max_zones = det_max[1:]

    first_flat = first_arr.ravel().astype(np.int64)
    ok_first = in_zone & (first_flat > 0)
    first_min = np.full(kept_count + 1, 99_999_999, dtype=np.int64)
    if bool(np.any(ok_first)):
        np.minimum.at(first_min, flat_lbl[ok_first], first_flat[ok_first])
    first_zones = first_min[1:]

    last_flat = last_arr.ravel().astype(np.int64)
    ok_last = in_zone & (last_flat > 0)
    last_max = np.zeros(kept_count + 1, dtype=np.int64)
    if bool(np.any(ok_last)):
        np.maximum.at(last_max, flat_lbl[ok_last], last_flat[ok_last])
    last_zones = last_max[1:]

    lc_flat = lc_arr.ravel()
    ok_lc = in_zone & (lc_flat > 0)
    lc_total = np.bincount(flat_lbl[ok_lc], minlength=kept_count + 1)[1:].astype(np.float64)

    def _lc_frac(code: int) -> NDArray[np.float64]:
        hit = ok_lc & (lc_flat == code)
        cnt = np.bincount(flat_lbl[hit], minlength=kept_count + 1)[1:].astype(np.float64)
        out = np.zeros(kept_count, dtype=np.float64)
        has_lc = lc_total > 0
        out[has_lc] = cnt[has_lc] / lc_total[has_lc]
        return out

    frac_settlement = _lc_frac(LAND_CONTEXT_SETTLEMENT)
    frac_cropland = _lc_frac(LAND_CONTEXT_CROPLAND)
    frac_aquaculture = _lc_frac(LAND_CONTEXT_AQUACULTURE_WATER)
    frac_other = _lc_frac(LAND_CONTEXT_OTHER)

    # Optional N2 physical E3 rasters (HAND 90 m, DEM 30 m, Slope 30 m)
    used_n2: list[str] = []
    hand_mean = np.full(kept_count, np.nan, dtype=np.float64)
    dem_mean = np.full(kept_count, np.nan, dtype=np.float64)
    slope_mean = np.full(kept_count, np.nan, dtype=np.float64)

    if n2_dir is not None and n2_dir.is_dir():
        n2_specs = [
            ("hand_merit_detection_90m_32748.tif", "hand"),
            ("dem_glo30_detection_30m_32748.tif", "dem"),
            ("slope_deg_detection_30m_32748.tif", "slope"),
        ]
        for fname, tag in n2_specs:
            warped = _warp_optional_raster(
                n2_dir / fname,
                dst_shape=expected_shape,
                dst_transform=transform,
                dst_crs=crs,
            )
            if warped is not None:
                used_n2.append(fname)
                zmean = _zonal_mean(labels, warped, kept_count)
                if tag == "hand":
                    hand_mean = zmean
                elif tag == "dem":
                    dem_mean = zmean
                elif tag == "slope":
                    slope_mean = zmean

    records: list[dict[str, Any]] = []
    for i in range(kept_count):
        f_date = int(first_zones[i]) if int(first_zones[i]) < 99_999_999 else None
        l_date = int(last_zones[i]) if int(last_zones[i]) > 0 else None
        records.append(
            {
                "area_m2": round(kept_areas[i], 2),
                "obs_count_mean": _opt_float(float(obs_mean[i]), 2),
                "detect_count_mean": _opt_float(float(det_mean[i]), 2),
                "detect_count_max": int(det_max_zones[i]),
                "freq_ratio_mean": _opt_float(float(freq_mean[i]), 4),
                "first_detected_yyyymmdd": f_date,
                "last_detected_yyyymmdd": l_date,
                "frac_settlement": round(float(frac_settlement[i]), 4),
                "frac_cropland": round(float(frac_cropland[i]), 4),
                "frac_aquaculture": round(float(frac_aquaculture[i]), 4),
                "frac_other": round(float(frac_other[i]), 4),
                "hand_mean_m": _opt_float(float(hand_mean[i]), 3),
                "dem_mean_m": _opt_float(float(dem_mean[i]), 3),
                "slope_mean_deg": _opt_float(float(slope_mean[i]), 3),
                "geometry": kept_geoms[i],
            }
        )

    gdf_metric = gpd.GeoDataFrame(records, geometry="geometry", crs=crs)
    gdf_wgs84 = gdf_metric.to_crs(epsg=4326)
    total_area_ha = round(sum(kept_areas) / 10_000.0, 2)

    return HotspotVectorizeResult(
        gdf_wgs84=gdf_wgs84,
        candidate_pixel_count=candidate_pixels,
        raw_polygon_count=raw_count,
        kept_polygon_count=kept_count,
        total_area_ha=total_area_ha,
        used_n2_rasters=used_n2,
    )
