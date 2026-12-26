"""Fast local/Colab hotspot polygon vectorization directly from completed N4 & N2 COGs.

Avoids Google Earth Engine `User memory limit exceeded` errors when running `reduceToVectors`
+ multi-band `reduceRegions` on top of a 9-year Sentinel-1 collection graph. Reads the
already-exported 20 m EPSG:32748 N4 COGs (and optional N2 DEM/Slope/HAND COGs), polygonizes
8-connected candidate regions >= MMU (5,000 m²), and computes exact vectorized zonal stats.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import rasterio
from numpy.typing import NDArray
from rasterio.features import rasterize, shapes
from rasterio.warp import Resampling, reproject
from shapely import prepare as shapely_prepare
from shapely.geometry import Point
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
    rtrw_mask_applied: bool = False
    e3_guard_dropped_count: int = 0


@dataclass(frozen=True)
class PreloadedN4Inputs:
    """Cached N4, N2 (warped), and optional RTRW 2025 masks on the N4 grid for fast sweeps."""

    shape: tuple[int, int]
    transform: Any
    crs: Any
    obs_arr: NDArray[Any]
    obs_nodata: Any
    det_arr: NDArray[Any]
    det_nodata: Any
    freq_arr: NDArray[np.float32]
    freq_nodata: Any
    valid_freq: NDArray[np.bool_]
    first_arr: NDArray[Any]
    last_arr: NDArray[Any]
    lc_arr: NDArray[Any]
    n2_arrays: dict[str, NDArray[np.float32]]
    used_n2_rasters: list[str]
    rtrw_aquaculture: NDArray[np.bool_] | None = None
    rtrw_builtup: NDArray[np.bool_] | None = None
    rtrw_cropland: NDArray[np.bool_] | None = None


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


def _zonal_mean_indexed(
    zone_lbls: NDArray[np.int32],
    zone_idx: NDArray[np.intp],
    values: NDArray[Any],
    num_zones: int,
    *,
    nodata: float | None = None,
) -> NDArray[np.float64]:
    vals = values.ravel()[zone_idx].astype(np.float64, copy=False)
    ok = np.isfinite(vals)
    if nodata is not None and np.isfinite(nodata):
        ok &= vals != float(nodata)
    counts = np.bincount(zone_lbls[ok], minlength=num_zones + 1)[1:]
    sums = np.bincount(zone_lbls[ok], weights=vals[ok], minlength=num_zones + 1)[1:]
    out = np.full(num_zones, np.nan, dtype=np.float64)
    has_data = counts > 0
    out[has_data] = sums[has_data] / counts[has_data]
    return out


def _zonal_min_indexed(
    zone_lbls: NDArray[np.int32],
    zone_idx: NDArray[np.intp],
    values: NDArray[Any],
    num_zones: int,
    *,
    nodata: float | None = None,
) -> NDArray[np.float64]:
    vals = values.ravel()[zone_idx].astype(np.float64, copy=False)
    ok = np.isfinite(vals)
    if nodata is not None and np.isfinite(nodata):
        ok &= vals != float(nodata)
    out = np.full(num_zones + 1, np.inf, dtype=np.float64)
    if bool(np.any(ok)):
        np.minimum.at(out, zone_lbls[ok], vals[ok])
    res = out[1:]
    res[~np.isfinite(res)] = np.nan
    return res


def _dilate_binary_mask_box(mask: NDArray[np.bool_], radius_px: int) -> NDArray[np.bool_]:
    """Exact O(N) separable box dilation of a 2D boolean mask without SciPy dependency."""
    if radius_px <= 0:
        return mask
    h, w = mask.shape
    p1 = np.pad(
        mask.astype(np.int32),
        ((0, 0), (radius_px + 1, radius_px)),
        mode="constant",
        constant_values=0,
    )
    c1 = np.cumsum(p1, axis=1)
    hsum = c1[:, 2 * radius_px + 1 :] - c1[:, :w]
    p2 = np.pad(
        (hsum > 0).astype(np.int32),
        ((radius_px + 1, radius_px), (0, 0)),
        mode="constant",
        constant_values=0,
    )
    c2 = np.cumsum(p2, axis=0)
    vsum = c2[2 * radius_px + 1 :, :] - c2[:h, :]
    return np.asarray(vsum > 0, dtype=np.bool_)


def _read_gpkg_with_fallback(path: Path, preferred_layer: str | None = None) -> gpd.GeoDataFrame:
    if preferred_layer:
        try:
            return gpd.read_file(path, layer=preferred_layer)
        except Exception:
            pass
    return gpd.read_file(path)


def _rasterize_rtrw_masks(
    rtrw_gpkg: Path,
    *,
    out_shape: tuple[int, int],
    transform: Any,
    crs: Any,
    layer: str | None = "land_context",
) -> tuple[NDArray[np.bool_], NDArray[np.bool_], NDArray[np.bool_]]:
    """Rasterize official RTRW 2025 aquaculture, built-up, and KP2B cropland zones onto N4 grid."""
    if not rtrw_gpkg.is_file():
        raise FileNotFoundError(f"Berkas masker RTRW 2025 tidak ditemukan: {rtrw_gpkg}")
    gdf = _read_gpkg_with_fallback(rtrw_gpkg, preferred_layer=layer)
    if "zone_class" not in gdf.columns:
        raise ValueError(
            f"Kolom 'zone_class' tidak ditemukan pada {rtrw_gpkg.name}: {list(gdf.columns)}"
        )
    gdf_m = gdf.to_crs(crs)

    def _burn(zone_name: str) -> NDArray[np.bool_]:
        sub = gdf_m[gdf_m["zone_class"] == zone_name]
        if sub.empty:
            return np.zeros(out_shape, dtype=bool)
        shapes_iter = [
            (geom, 1) for geom in sub.geometry if geom is not None and not geom.is_empty
        ]
        if not shapes_iter:
            return np.zeros(out_shape, dtype=bool)
        burned = rasterize(
            shapes_iter,
            out_shape=out_shape,
            transform=transform,
            fill=0,
            dtype="uint8",
        )
        return np.asarray(burned, dtype=np.bool_)

    return _burn("aquaculture"), _burn("builtup_rtrw"), _burn("cropland_kp2b")


def preload_n4_vectorize_inputs(
    n4_dir: Path,
    *,
    n2_dir: Path | None = None,
    rtrw_gpkg: Path | None = None,
    rtrw_layer: str | None = "land_context",
) -> PreloadedN4Inputs:
    """Load N4 rasters, warp optional N2 E3 rasters, and rasterize optional RTRW 2025 once."""
    unpack_s1_anomaly_stack_if_needed(n4_dir)
    required_files = {
        "obs_count": _resolve_n4_raster(n4_dir, "s1_obs_count"),
        "detect_count": _resolve_n4_raster(n4_dir, "s1_detect_count"),
        "freq_ratio": _resolve_n4_raster(n4_dir, "s1_freq_ratio"),
        "first_date": _resolve_n4_raster(n4_dir, "s1_first_detected"),
        "last_date": _resolve_n4_raster(n4_dir, "s1_last_detected"),
        "land_context": _resolve_n4_raster(n4_dir, "land_context"),
    }
    missing = [str(p) for p in required_files.values() if not p.is_file()]
    if missing:
        raise FileNotFoundError(
            "Berkas N4 belum lengkap untuk vektorisasi N5: " + ", ".join(missing)
        )

    obs_arr, transform, crs, obs_nodata = _read_single_band(required_files["obs_count"])
    det_arr, _, _, det_nodata = _read_single_band(required_files["detect_count"])
    freq_raw, _, _, freq_nodata = _read_single_band(required_files["freq_ratio"])
    first_arr, _, _, _ = _read_single_band(required_files["first_date"])
    last_arr, _, _, _ = _read_single_band(required_files["last_date"])
    lc_arr, _, _, _ = _read_single_band(required_files["land_context"])

    expected_shape = obs_arr.shape
    for key, arr in (
        ("detect_count", det_arr),
        ("freq_ratio", freq_raw),
        ("first_date", first_arr),
        ("last_date", last_arr),
        ("land_context", lc_arr),
    ):
        if arr.shape != expected_shape:
            raise ValueError(
                f"Dimensi raster N4 tidak seragam: {key}={arr.shape} vs obs_count={expected_shape}"
            )

    freq_f = freq_raw.astype(np.float32, copy=False)
    valid_freq = np.isfinite(freq_f)
    if freq_nodata is not None and np.isfinite(freq_nodata):
        valid_freq &= freq_f != np.float32(freq_nodata)

    n2_arrays: dict[str, NDArray[np.float32]] = {}
    used_n2: list[str] = []
    if n2_dir is not None and n2_dir.is_dir():
        dem_candidates = [
            "dem_fabdem_detection_30m_32748.tif",
            "dem_glo30_detection_30m_32748.tif",
        ]
        chosen_dem = next((f for f in dem_candidates if (n2_dir / f).is_file()), dem_candidates[1])
        n2_specs = [
            ("hand_merit_detection_90m_32748.tif", "hand"),
            (chosen_dem, "dem"),
            ("slope_deg_detection_30m_32748.tif", "slope"),
            ("local_rel_elev_detection_30m_32748.tif", "local_rel_elev"),
            ("dist_river_detection_30m_32748.tif", "dist_river"),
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
                n2_arrays[tag] = warped

    rtrw_aqua: NDArray[np.bool_] | None = None
    rtrw_builtup: NDArray[np.bool_] | None = None
    rtrw_cropland: NDArray[np.bool_] | None = None
    if rtrw_gpkg is not None:
        rtrw_aqua, rtrw_builtup, rtrw_cropland = _rasterize_rtrw_masks(
            rtrw_gpkg,
            out_shape=expected_shape,
            transform=transform,
            crs=crs,
            layer=rtrw_layer,
        )

    return PreloadedN4Inputs(
        shape=expected_shape,
        transform=transform,
        crs=crs,
        obs_arr=obs_arr,
        obs_nodata=obs_nodata,
        det_arr=det_arr,
        det_nodata=det_nodata,
        freq_arr=freq_f,
        freq_nodata=freq_nodata,
        valid_freq=valid_freq,
        first_arr=first_arr,
        last_arr=last_arr,
        lc_arr=lc_arr,
        n2_arrays=n2_arrays,
        used_n2_rasters=used_n2,
        rtrw_aquaculture=rtrw_aqua,
        rtrw_builtup=rtrw_builtup,
        rtrw_cropland=rtrw_cropland,
    )


def _opt_float(val: float, digits: int = 4) -> float | None:
    if not np.isfinite(val):
        return None
    return round(float(val), digits)


def merge_s1_detect_date_chunks_if_needed(n4_dir: Path) -> Path | None:
    """Merge multi-period `s1_detect_dates_<period>_{scale}m_32748.tif` chunks into 1 stack.

    Produces an exact mathematical equivalent of a single full-archive GEE run:
      - Band 1 (`detect_count`): sum across all period chunks
      - Band 2 (`first_detected_yyyymmdd`): minimum non-zero date across all chunks
      - Band 3 (`last_detected_yyyymmdd`): maximum date across all chunks
    """
    for scale_tag in ("10m", "20m"):
        chunk_paths = sorted(
            p
            for p in n4_dir.glob(f"s1_detect_dates_*_{scale_tag}_32748.tif")
            if p.name != f"s1_detect_dates_stack_{scale_tag}_32748.tif"
        )
        if not chunk_paths:
            continue

        merged_path = n4_dir / f"s1_detect_dates_stack_{scale_tag}_32748.tif"
        newest_chunk_mtime = max(p.stat().st_mtime for p in chunk_paths)
        if merged_path.is_file() and merged_path.stat().st_mtime >= newest_chunk_mtime:
            return merged_path

        with rasterio.open(chunk_paths[0]) as first_src:
            height, width = first_src.height, first_src.width
            crs, transform = first_src.crs, first_src.transform

        total_det = np.zeros((height, width), dtype=np.int32)
        min_first = np.full((height, width), 99_999_999, dtype=np.int32)
        max_last = np.zeros((height, width), dtype=np.int32)

        for cp in chunk_paths:
            with rasterio.open(cp) as src:
                if src.count < 3 or src.height != height or src.width != width:
                    raise ValueError(
                        f"Chunk {cp.name} dimensi/band tidak cocok: "
                        f"({src.count}, {src.height}, {src.width}) vs (3, {height}, {width})"
                    )
                det = src.read(1).astype(np.int32, copy=False)
                fdt = src.read(2).astype(np.int32, copy=False)
                ldt = src.read(3).astype(np.int32, copy=False)
                total_det += np.where(det > 0, det, 0)
                has_first = fdt > 0
                min_first = np.where(has_first & (fdt < min_first), fdt, min_first)
                max_last = np.maximum(max_last, np.where(ldt > 0, ldt, 0))

        first_out = np.where(min_first < 99_999_999, min_first, 0).astype(np.int32)
        with rasterio.open(
            merged_path,
            "w",
            driver="GTiff",
            height=height,
            width=width,
            count=3,
            dtype=np.int32,
            crs=crs,
            transform=transform,
            nodata=0,
            tiled=True,
            blockxsize=512,
            blockysize=512,
            compress="deflate",
            predictor=2,
        ) as dst:
            dst.write(total_det, 1)
            dst.write(first_out, 2)
            dst.write(max_last, 3)
        return merged_path
    return None


def unpack_s1_anomaly_stack_if_needed(n4_dir: Path) -> list[str]:
    """Unpack N4 multi-band stack (`s1_detect_dates_stack` 3-band or `s1_anomaly_stack` 4-band).

    - Automatically merges `s1_detect_dates_<period>_{scale}m_32748.tif` chunks first if present.
    - 3-band `s1_detect_dates_stack_{scale}m_32748.tif` (Stage 4B fast Asset pipeline):
      unpacks `detect_count`, `first_detected`, `last_detected`, and computes `s1_freq_ratio`
      locally in NumPy from `detect_count / s1_obs_count` (< 2 s, zero extra GEE time).
    - 4-band `s1_anomaly_stack_{scale}m_32748.tif`: unpacks all 4 bands directly.
    """
    merge_s1_detect_date_chunks_if_needed(n4_dir)
    unpacked: list[str] = []
    for scale_tag in ("10m", "20m"):
        stack3_path = n4_dir / f"s1_detect_dates_stack_{scale_tag}_32748.tif"
        stack4_path = n4_dir / f"s1_anomaly_stack_{scale_tag}_32748.tif"

        if stack3_path.is_file():
            obs_path = n4_dir / f"s1_obs_count_{scale_tag}_32748.tif"
            targets3: list[tuple[int, str, Any, float | int]] = [
                (1, f"s1_detect_count_{scale_tag}_32748.tif", np.uint16, 0),
                (2, f"s1_first_detected_{scale_tag}_32748.tif", np.int32, 0),
                (3, f"s1_last_detected_{scale_tag}_32748.tif", np.int32, 0),
            ]
            freq_fname = f"s1_freq_ratio_{scale_tag}_32748.tif"
            s3_mtime = stack3_path.stat().st_mtime
            expected_files = [fname for _, fname, _, _ in targets3] + (
                [freq_fname] if obs_path.is_file() else []
            )
            needs_s3 = any(
                (not (n4_dir / fname).is_file()) or ((n4_dir / fname).stat().st_mtime < s3_mtime)
                for fname in expected_files
            )
            if needs_s3:
                with rasterio.open(stack3_path) as src:
                    if src.count >= 3:
                        base_profile = {
                            "driver": "GTiff",
                            "height": src.height,
                            "width": src.width,
                            "count": 1,
                            "crs": src.crs,
                            "transform": src.transform,
                            "tiled": True,
                            "blockxsize": 512,
                            "blockysize": 512,
                            "compress": "deflate",
                        }
                        ov_levels = [
                            f for f in (2, 4, 8, 16) if min(src.height, src.width) // f >= 2
                        ]
                        det_arr_f32: NDArray[np.float32] | None = None
                        for band_idx, fname, out_dtype, out_nodata in targets3:
                            raw = src.read(band_idx)
                            cleaned = np.where(np.isfinite(raw) & (raw > 0), np.rint(raw), 0)
                            arr = cleaned.astype(out_dtype)
                            if band_idx == 1:
                                det_arr_f32 = arr.astype(np.float32)
                            with rasterio.open(
                                n4_dir / fname,
                                "w",
                                **base_profile,
                                dtype=arr.dtype,
                                nodata=out_nodata,
                                predictor=2,
                            ) as dst:
                                dst.write(arr, 1)
                                if ov_levels:
                                    dst.build_overviews(ov_levels, Resampling.average)
                                    dst.update_tags(ns="rio_overview", resampling="average")
                            unpacked.append(fname)

                        if obs_path.is_file() and det_arr_f32 is not None:
                            with rasterio.open(obs_path) as obs_src:
                                obs_f32 = obs_src.read(1).astype(np.float32)
                            valid_obs = np.isfinite(obs_f32) & (obs_f32 > 0.0)
                            freq_arr = np.full(obs_f32.shape, -9999.0, dtype=np.float32)
                            np.divide(det_arr_f32, obs_f32, out=freq_arr, where=valid_obs)
                            freq_arr = np.where(
                                valid_obs, np.clip(freq_arr, 0.0, 1.0), np.float32(-9999.0)
                            )
                            with rasterio.open(
                                n4_dir / freq_fname,
                                "w",
                                **base_profile,
                                dtype=np.float32,
                                nodata=-9999.0,
                                predictor=3,
                            ) as dst:
                                dst.write(freq_arr, 1)
                                if ov_levels:
                                    dst.build_overviews(ov_levels, Resampling.average)
                                    dst.update_tags(ns="rio_overview", resampling="average")
                            unpacked.append(freq_fname)
                continue

        if not stack4_path.is_file():
            continue

        targets4: list[tuple[int, str, Any, float | int]] = [
            (1, f"s1_detect_count_{scale_tag}_32748.tif", np.uint16, 0),
            (2, f"s1_freq_ratio_{scale_tag}_32748.tif", np.float32, -9999.0),
            (3, f"s1_first_detected_{scale_tag}_32748.tif", np.int32, 0),
            (4, f"s1_last_detected_{scale_tag}_32748.tif", np.int32, 0),
        ]
        stack_mtime = stack4_path.stat().st_mtime
        needs_unpack = any(
            (not (n4_dir / fname).is_file()) or ((n4_dir / fname).stat().st_mtime < stack_mtime)
            for _, fname, _, _ in targets4
        )
        if not needs_unpack:
            continue

        with rasterio.open(stack4_path) as src:
            if src.count < 4:
                continue
            base_profile = {
                "driver": "GTiff",
                "height": src.height,
                "width": src.width,
                "count": 1,
                "crs": src.crs,
                "transform": src.transform,
                "tiled": True,
                "blockxsize": 512,
                "blockysize": 512,
                "compress": "deflate",
            }
            ov_levels4 = [f for f in (2, 4, 8, 16) if min(src.height, src.width) // f >= 2]
            for band_idx, fname, out_dtype, out_nodata in targets4:
                raw = src.read(band_idx)
                if out_dtype is np.float32:
                    arr = raw.astype(np.float32, copy=False)
                    arr = np.where(np.isfinite(arr) & (arr >= 0.0), arr, np.float32(out_nodata))
                    predictor = 3
                else:
                    cleaned = np.where(np.isfinite(raw) & (raw > 0.0), np.rint(raw), 0.0)
                    arr = cleaned.astype(out_dtype)
                    predictor = 2
                out_path = n4_dir / fname
                with rasterio.open(
                    out_path,
                    "w",
                    **base_profile,
                    dtype=arr.dtype,
                    nodata=out_nodata,
                    predictor=predictor,
                ) as dst:
                    dst.write(arr, 1)
                    if ov_levels4:
                        dst.build_overviews(ov_levels4, Resampling.average)
                        dst.update_tags(ns="rio_overview", resampling="average")
                unpacked.append(fname)
    return unpacked


def _resolve_n4_raster(n4_dir: Path, stem_prefix: str) -> Path:
    """Resolve 10 m (v1-validated) or 20 m (v0-prototype) N4 COG filename."""
    for scale_tag in ("10m", "20m"):
        candidate = n4_dir / f"{stem_prefix}_{scale_tag}_32748.tif"
        if candidate.is_file():
            return candidate
    return n4_dir / f"{stem_prefix}_20m_32748.tif"


def vectorize_hotspots_from_n4_cogs(
    n4_dir: Path,
    *,
    n2_dir: Path | None = None,
    rtrw_gpkg: Path | None = None,
    rtrw_layer: str | None = "land_context",
    min_detections: int = 3,
    min_detections_settlement: int | None = None,
    min_detections_cropland: int | None = None,
    min_frequency: float = 0.05,
    min_freq_settlement: float | None = None,
    min_freq_cropland: float | None = None,
    min_freq_other: float | None = None,
    min_obs: int = 10,
    min_mapping_unit_m2: float = 5000.0,
    adaptive_mmu: bool = False,
    mmu_settlement_m2: float = 1500.0,
    mmu_cropland_m2: float = 5000.0,
    settlement_mmu_min_frac: float = 0.15,
    apply_e3_physical_guard: bool = False,
    e3_settlement_max_hand_m: float = 8.0,
    e3_settlement_max_dist_river_m: float = 1000.0,
    e3_settlement_max_rel_elev_m: float = 0.5,
    e3_cropland_max_hand_m: float = 2.5,
    e3_cropland_max_dist_river_m: float = 400.0,
    e3_cropland_extreme_freq: float | None = None,
    exclude_rtrw_aquaculture: bool = True,
    rtrw_builtup_promote_other: bool = True,
    apply_floodplain_corridor_mask: bool = False,
    peri_urban_buffer_m: float = 100.0,
    peri_urban_max_hand_m: float = 3.5,
    peri_urban_max_dist_river_m: float = 200.0,
    river_corridor_max_hand_m: float = 1.5,
    river_corridor_max_dist_river_m: float = 100.0,
    min_freq_cropland_river: float | None = None,
    min_freq_cropland_midfield: float = 0.10,
    non_cropland_upland_max_hand_m: float = 4.0,
    non_cropland_upland_max_dist_river_m: float = 400.0,
    simplify_tolerance_m: float = 0.0,
    preloaded: PreloadedN4Inputs | None = None,
) -> HotspotVectorizeResult:
    """Vectorize candidate inundation hotspot polygons from completed N4 (and optional N2/RTRW).

    Supports both `v0-prototype` (uniform 5,000 m² MMU and uniform frequency threshold) and
    `v1-candidate` / `v1-validated` (ADR-039 / PRD v1.1 adaptive MMU, context-adaptive
    frequency thresholds for settlement vs irrigated cropland, official RTRW 2025 masking,
    FABDEM + official river E3 physical guard, and light metric geometry simplification).

    Returns a GeoDataFrame in EPSG:4326 with the exact schema expected by N6, N7, and P4:
      area_m2, obs_count_mean, detect_count_mean, detect_count_max, freq_ratio_mean,
      first_detected_yyyymmdd, last_detected_yyyymmdd, frac_settlement, frac_cropland,
      frac_aquaculture, frac_other, hand_mean_m, dem_mean_m, slope_mean_deg,
      local_rel_elev_mean_m, distance_to_river_min_m.
    """
    data = (
        preloaded
        if preloaded is not None
        else preload_n4_vectorize_inputs(
            n4_dir,
            n2_dir=n2_dir,
            rtrw_gpkg=rtrw_gpkg,
            rtrw_layer=rtrw_layer,
        )
    )

    obs_arr = data.obs_arr
    det_arr = data.det_arr
    freq_f = data.freq_arr
    valid_freq = data.valid_freq
    first_arr = data.first_arr
    last_arr = data.last_arr
    transform = data.transform
    crs = data.crs
    expected_shape = data.shape

    rtrw_applied = data.rtrw_aquaculture is not None
    if rtrw_applied:
        assert data.rtrw_aquaculture is not None
        assert data.rtrw_builtup is not None
        assert data.rtrw_cropland is not None
        lc_eff = data.lc_arr.copy()
        lc_eff[data.rtrw_aquaculture] = LAND_CONTEXT_AQUACULTURE_WATER
        non_aqua = lc_eff != LAND_CONTEXT_AQUACULTURE_WATER
        # RTRW 2025 builtup_rtrw is a 20-year zoning plan (contains active rice fields);
        # never overwrite physical WorldCover cropland — optionally promote only OTHER yards.
        if rtrw_builtup_promote_other:
            lc_eff[data.rtrw_builtup & (lc_eff == LAND_CONTEXT_OTHER)] = LAND_CONTEXT_SETTLEMENT
        crop_eligible = (
            data.rtrw_cropland
            & non_aqua
            & (lc_eff != LAND_CONTEXT_SETTLEMENT)
            & (lc_eff != LAND_CONTEXT_CROPLAND)
        )
        lc_eff[crop_eligible] = LAND_CONTEXT_CROPLAND
    else:
        lc_eff = data.lc_arr

    eff_min_freq_sett = min_frequency if min_freq_settlement is None else min_freq_settlement
    eff_min_freq_crop = min_frequency if min_freq_cropland is None else min_freq_cropland
    eff_min_freq_other = (
        (eff_min_freq_sett if min_freq_settlement is not None else min_frequency)
        if min_freq_other is None
        else min_freq_other
    )
    eff_min_det_sett = (
        min_detections if min_detections_settlement is None else min_detections_settlement
    )
    eff_min_det_crop = (
        min_detections if min_detections_cropland is None else min_detections_cropland
    )

    is_sett_px = lc_eff == LAND_CONTEXT_SETTLEMENT
    is_crop_px = lc_eff == LAND_CONTEXT_CROPLAND

    if (
        not apply_floodplain_corridor_mask
        and eff_min_freq_sett == eff_min_freq_crop == eff_min_freq_other
        and eff_min_det_sett == eff_min_det_crop == min_detections
    ):
        candidate_mask = (
            valid_freq
            & (det_arr >= min_detections)
            & (freq_f >= min_frequency)
            & (obs_arr >= min_obs)
        )
    else:
        px_min_freq = np.full(expected_shape, np.float32(eff_min_freq_other), dtype=np.float32)
        px_min_freq[is_sett_px] = np.float32(eff_min_freq_sett)
        px_min_freq[is_crop_px] = np.float32(eff_min_freq_crop)

        upland_drop_mask: NDArray[np.bool_] | None = None
        if (
            apply_floodplain_corridor_mask
            and "hand" in data.n2_arrays
            and "dist_river" in data.n2_arrays
        ):
            hand_grid = data.n2_arrays["hand"]
            dist_grid = data.n2_arrays["dist_river"]
            valid_e3 = np.isfinite(hand_grid) & np.isfinite(dist_grid)
            px_size_m = max(1.0, abs(float(transform.a)))
            peri_px = max(1, round(peri_urban_buffer_m / px_size_m))
            peri_ring = _dilate_binary_mask_box(is_sett_px, peri_px)
            peri_zone = (
                valid_e3
                & peri_ring
                & (hand_grid <= np.float32(peri_urban_max_hand_m))
                & (dist_grid <= np.float32(peri_urban_max_dist_river_m))
            )
            riv_zone = (
                valid_e3
                & (hand_grid <= np.float32(river_corridor_max_hand_m))
                & (dist_grid <= np.float32(river_corridor_max_dist_river_m))
            )
            eff_crop_riv = (
                eff_min_freq_crop if min_freq_cropland_river is None else min_freq_cropland_river
            )
            crop_only_riv = is_crop_px & (~peri_zone) & riv_zone
            crop_midfield = is_crop_px & (~peri_zone) & (~riv_zone)
            px_min_freq[crop_only_riv] = np.float32(eff_crop_riv)
            px_min_freq[crop_midfield] = np.float32(min_freq_cropland_midfield)
            upland_drop_mask = (
                (~is_crop_px)
                & valid_e3
                & (hand_grid > np.float32(non_cropland_upland_max_hand_m))
                & (dist_grid > np.float32(non_cropland_upland_max_dist_river_m))
            )
            del peri_ring, peri_zone, riv_zone, crop_only_riv, crop_midfield

        px_min_det = np.full(expected_shape, min_detections, dtype=np.uint16)
        px_min_det[is_sett_px] = eff_min_det_sett
        px_min_det[is_crop_px] = eff_min_det_crop

        candidate_mask = (
            valid_freq
            & (det_arr >= px_min_det)
            & (freq_f >= px_min_freq)
            & (obs_arr >= min_obs)
        )
        if upland_drop_mask is not None:
            candidate_mask &= ~upland_drop_mask
            del upland_drop_mask
        del px_min_freq, px_min_det

    if rtrw_applied and exclude_rtrw_aquaculture and data.rtrw_aquaculture is not None:
        candidate_mask &= ~data.rtrw_aquaculture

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
        "local_rel_elev_mean_m",
        "distance_to_river_min_m",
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
            used_n2_rasters=list(data.used_n2_rasters),
            rtrw_mask_applied=rtrw_applied,
            e3_guard_dropped_count=0,
        )

    # Polygonize 8-connected components directly in metric CRS (EPSG:32748) via GDAL C++ engine.
    # Drop isolated 1-pixel islands (zero 8-neighbors) in ~0.1s NumPy when MMU > 1 px,
    # then reject remaining tiny specks via O(1) bbox area before allocating Shapely objects.
    pre_filter_mmu = (
        min(mmu_settlement_m2, mmu_cropland_m2) if adaptive_mmu else min_mapping_unit_m2
    )
    pixel_area_m2 = abs(float(transform.a * transform.e))
    if pre_filter_mmu > pixel_area_m2 * 1.5 and expected_shape[0] >= 3 and expected_shape[1] >= 3:
        padded = np.pad(candidate_mask, 1, mode="constant", constant_values=False)
        has_neighbor = (
            padded[:-2, :-2]
            | padded[:-2, 1:-1]
            | padded[:-2, 2:]
            | padded[1:-1, :-2]
            | padded[1:-1, 2:]
            | padded[2:, :-2]
            | padded[2:, 1:-1]
            | padded[2:, 2:]
        )
        mask_u8 = (candidate_mask & has_neighbor).astype(np.uint8)
        del padded, has_neighbor
    else:
        mask_u8 = candidate_mask.astype(np.uint8)
    kept_geoms: list[Any] = []
    kept_areas: list[float] = []
    raw_count = 0
    for geom_dict, val in shapes(mask_u8, mask=mask_u8, connectivity=8, transform=transform):
        if int(val) != 1:
            continue
        raw_count += 1
        coords = geom_dict.get("coordinates")
        if coords and coords[0]:
            ring = coords[0]
            xs = [pt[0] for pt in ring]
            ys = [pt[1] for pt in ring]
            if (max(xs) - min(xs)) * (max(ys) - min(ys)) < pre_filter_mmu:
                continue
        poly = shapely_shape(geom_dict)
        if not poly.is_valid:
            poly = make_valid(poly)
        area_m2 = float(poly.area)
        if area_m2 >= pre_filter_mmu:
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
            used_n2_rasters=list(data.used_n2_rasters),
            rtrw_mask_applied=rtrw_applied,
            e3_guard_dropped_count=0,
        )

    # Rasterize kept polygons once into integer zone IDs 1..K for O(N) vectorized zonal stats.
    labels = rasterize(
        [(geom, idx) for idx, geom in enumerate(kept_geoms, start=1)],
        out_shape=expected_shape,
        transform=transform,
        fill=0,
        dtype="int32",
    )

    # Index only pixels inside kept polygons (~1-2% of raster) to avoid 400+ MB full-grid copies.
    flat_lbl = labels.ravel()
    zone_idx = np.flatnonzero(flat_lbl > 0)
    zone_lbls = flat_lbl[zone_idx]
    del labels

    obs_mean = _zonal_mean_indexed(zone_lbls, zone_idx, obs_arr, kept_count, nodata=data.obs_nodata)
    det_mean = _zonal_mean_indexed(zone_lbls, zone_idx, det_arr, kept_count, nodata=data.det_nodata)
    freq_mean = _zonal_mean_indexed(
        zone_lbls, zone_idx, freq_f, kept_count, nodata=data.freq_nodata
    )

    det_zone = det_arr.ravel()[zone_idx].astype(np.int64, copy=False)
    det_max = np.zeros(kept_count + 1, dtype=np.int64)
    np.maximum.at(det_max, zone_lbls, det_zone)
    det_max_zones = det_max[1:]

    first_zone = first_arr.ravel()[zone_idx].astype(np.int64, copy=False)
    ok_first = first_zone > 0
    first_min = np.full(kept_count + 1, 99_999_999, dtype=np.int64)
    if bool(np.any(ok_first)):
        np.minimum.at(first_min, zone_lbls[ok_first], first_zone[ok_first])
    first_zones = first_min[1:]

    last_zone = last_arr.ravel()[zone_idx].astype(np.int64, copy=False)
    ok_last = last_zone > 0
    last_max = np.zeros(kept_count + 1, dtype=np.int64)
    if bool(np.any(ok_last)):
        np.maximum.at(last_max, zone_lbls[ok_last], last_zone[ok_last])
    last_zones = last_max[1:]

    lc_zone = lc_eff.ravel()[zone_idx]
    ok_lc = lc_zone > 0
    lc_total = np.bincount(zone_lbls[ok_lc], minlength=kept_count + 1)[1:].astype(np.float64)

    def _lc_frac(code: int) -> NDArray[np.float64]:
        hit = ok_lc & (lc_zone == code)
        cnt = np.bincount(zone_lbls[hit], minlength=kept_count + 1)[1:].astype(np.float64)
        out = np.zeros(kept_count, dtype=np.float64)
        has_lc = lc_total > 0
        out[has_lc] = cnt[has_lc] / lc_total[has_lc]
        return out

    frac_settlement = _lc_frac(LAND_CONTEXT_SETTLEMENT)
    frac_cropland = _lc_frac(LAND_CONTEXT_CROPLAND)
    frac_aquaculture = _lc_frac(LAND_CONTEXT_AQUACULTURE_WATER)
    frac_other = _lc_frac(LAND_CONTEXT_OTHER)

    # Optional N2 physical E3 rasters (HAND, DEM, Slope, Local Relative Elevation, Dist to River)
    used_n2 = list(data.used_n2_rasters)
    hand_mean = (
        _zonal_mean_indexed(zone_lbls, zone_idx, data.n2_arrays["hand"], kept_count)
        if "hand" in data.n2_arrays
        else np.full(kept_count, np.nan, dtype=np.float64)
    )
    dem_mean = (
        _zonal_mean_indexed(zone_lbls, zone_idx, data.n2_arrays["dem"], kept_count)
        if "dem" in data.n2_arrays
        else np.full(kept_count, np.nan, dtype=np.float64)
    )
    slope_mean = (
        _zonal_mean_indexed(zone_lbls, zone_idx, data.n2_arrays["slope"], kept_count)
        if "slope" in data.n2_arrays
        else np.full(kept_count, np.nan, dtype=np.float64)
    )
    rel_elev_mean = (
        _zonal_mean_indexed(zone_lbls, zone_idx, data.n2_arrays["local_rel_elev"], kept_count)
        if "local_rel_elev" in data.n2_arrays
        else np.full(kept_count, np.nan, dtype=np.float64)
    )
    dist_river_min = (
        _zonal_min_indexed(zone_lbls, zone_idx, data.n2_arrays["dist_river"], kept_count)
        if "dist_river" in data.n2_arrays
        else np.full(kept_count, np.nan, dtype=np.float64)
    )

    records: list[dict[str, Any]] = []
    kept_final_areas: list[float] = []
    e3_guard_dropped = 0
    for i in range(kept_count):
        area_i = kept_areas[i]
        fs_i = float(frac_settlement[i])
        fc_i = float(frac_cropland[i])
        fa_i = float(frac_aquaculture[i])
        fo_i = float(frac_other[i])

        if adaptive_mmu:
            required_mmu = (
                mmu_settlement_m2 if fs_i >= settlement_mmu_min_frac else mmu_cropland_m2
            )
            if area_i < required_mmu:
                continue

        hm_i = _opt_float(float(hand_mean[i]), 3)
        dm_i = _opt_float(float(dem_mean[i]), 3)
        sm_i = _opt_float(float(slope_mean[i]), 3)
        rm_i = _opt_float(float(rel_elev_mean[i]), 3)
        dr_i = _opt_float(float(dist_river_min[i]), 1)
        fr_i = _opt_float(float(freq_mean[i]), 4)

        if apply_e3_physical_guard:
            has_any_e3 = any(v is not None for v in (hm_i, dr_i, rm_i))
            if has_any_e3:
                is_pure_cropland = fc_i >= 0.50 and fs_i < settlement_mmu_min_frac
                if is_pure_cropland:
                    near_floodplain = (
                        (hm_i is not None and hm_i <= e3_cropland_max_hand_m)
                        and (dr_i is not None and dr_i <= e3_cropland_max_dist_river_m)
                    )
                    extreme_freq_ok = (
                        e3_cropland_extreme_freq is not None
                        and fr_i is not None
                        and fr_i >= e3_cropland_extreme_freq
                    )
                    if not (near_floodplain or extreme_freq_ok):
                        e3_guard_dropped += 1
                        continue
                else:
                    settlement_ok = (
                        (hm_i is not None and hm_i <= e3_settlement_max_hand_m)
                        or (dr_i is not None and dr_i <= e3_settlement_max_dist_river_m)
                        or (rm_i is not None and rm_i <= e3_settlement_max_rel_elev_m)
                    )
                    if not settlement_ok:
                        e3_guard_dropped += 1
                        continue

        geom_out = kept_geoms[i]
        if simplify_tolerance_m > 0.0:
            simplified = geom_out.simplify(simplify_tolerance_m, preserve_topology=True)
            if not simplified.is_valid:
                simplified = make_valid(simplified)
            if not simplified.is_empty:
                geom_out = simplified
                area_i = float(geom_out.area)

        f_date = int(first_zones[i]) if int(first_zones[i]) < 99_999_999 else None
        l_date = int(last_zones[i]) if int(last_zones[i]) > 0 else None
        kept_final_areas.append(area_i)
        records.append(
            {
                "area_m2": round(area_i, 2),
                "obs_count_mean": _opt_float(float(obs_mean[i]), 2),
                "detect_count_mean": _opt_float(float(det_mean[i]), 2),
                "detect_count_max": int(det_max_zones[i]),
                "freq_ratio_mean": fr_i,
                "first_detected_yyyymmdd": f_date,
                "last_detected_yyyymmdd": l_date,
                "frac_settlement": round(fs_i, 4),
                "frac_cropland": round(fc_i, 4),
                "frac_aquaculture": round(fa_i, 4),
                "frac_other": round(fo_i, 4),
                "hand_mean_m": hm_i,
                "dem_mean_m": dm_i,
                "slope_mean_deg": sm_i,
                "local_rel_elev_mean_m": rm_i,
                "distance_to_river_min_m": dr_i,
                "geometry": geom_out,
            }
        )

    if not records:
        empty_gdf = gpd.GeoDataFrame(columns=columns, geometry="geometry", crs="EPSG:4326")
        return HotspotVectorizeResult(
            gdf_wgs84=empty_gdf,
            candidate_pixel_count=candidate_pixels,
            raw_polygon_count=raw_count,
            kept_polygon_count=0,
            total_area_ha=0.0,
            used_n2_rasters=used_n2,
            rtrw_mask_applied=rtrw_applied,
            e3_guard_dropped_count=e3_guard_dropped,
        )

    gdf_metric = gpd.GeoDataFrame(records, geometry="geometry", crs=crs)
    gdf_wgs84 = gdf_metric.to_crs(epsg=4326)
    total_area_ha = round(sum(kept_final_areas) / 10_000.0, 2)

    return HotspotVectorizeResult(
        gdf_wgs84=gdf_wgs84,
        candidate_pixel_count=candidate_pixels,
        raw_polygon_count=raw_count,
        kept_polygon_count=len(records),
        total_area_ha=total_area_ha,
        used_n2_rasters=used_n2,
        rtrw_mask_applied=rtrw_applied,
        e3_guard_dropped_count=e3_guard_dropped,
    )


@dataclass(frozen=True)
class BpbdValidationSummary:
    """Quantitative hotspot validation against official BPBD D-10 records (PRD v1.1 §9.2)."""

    bpbd_total_verified: int
    bpbd_precise_verified: int
    recalled_precise_events: int
    recall_precise: float | None
    settlement_mixed_polygons: int
    supported_settlement_mixed_polygons: int
    precision_settlement_mixed: float | None
    f1_settlement_mixed: float | None
    cropland_polygons: int
    cropland_uncorroborated_polygons: int
    cropland_fpr: float | None
    recall_target: float
    precision_target: float
    cropland_fpr_target: float
    meets_v1_validated_targets: bool
    recommended_validation_status: str
    recommended_methodology_version: str
    corroboration_mode: str = "centroid_buffer"
    affected_village_polygon_count: int = 0
    evaluated_within_admin_boundary: bool = False
    out_of_boundary_polygons_excluded: int = 0
    sar_detectable_precise_events: int | None = None
    recall_sar_detectable: float | None = None
    temporal_coverage_note: str | None = None

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "bpbd_total_verified": self.bpbd_total_verified,
            "bpbd_precise_verified": self.bpbd_precise_verified,
            "recalled_precise_events": self.recalled_precise_events,
            "recall_precise": self.recall_precise,
            "sar_detectable_precise_events": self.sar_detectable_precise_events,
            "recall_sar_detectable": self.recall_sar_detectable,
            "settlement_mixed_polygons": self.settlement_mixed_polygons,
            "supported_settlement_mixed_polygons": self.supported_settlement_mixed_polygons,
            "precision_settlement_mixed": self.precision_settlement_mixed,
            "f1_settlement_mixed": self.f1_settlement_mixed,
            "cropland_polygons": self.cropland_polygons,
            "cropland_uncorroborated_polygons": self.cropland_uncorroborated_polygons,
            "cropland_fpr": self.cropland_fpr,
            "corroboration_mode": self.corroboration_mode,
            "affected_village_polygon_count": self.affected_village_polygon_count,
            "evaluated_within_admin_boundary": self.evaluated_within_admin_boundary,
            "out_of_boundary_polygons_excluded": self.out_of_boundary_polygons_excluded,
            "targets": {
                "recall_min": self.recall_target,
                "precision_min": self.precision_target,
                "cropland_fpr_max": self.cropland_fpr_target,
            },
            "meets_v1_validated_targets": self.meets_v1_validated_targets,
            "recommended_validation_status": self.recommended_validation_status,
            "recommended_methodology_version": self.recommended_methodology_version,
        }
        if self.temporal_coverage_note:
            payload["temporal_coverage_note"] = self.temporal_coverage_note
        return payload


def _count_sar_detectable_precise_points(
    prec_metric: gpd.GeoDataFrame,
    n4_detect_count_raster: Path,
    *,
    exact_buffer_m: float,
    approx_buffer_m: float,
) -> int:
    """Count precise BPBD points with at least 1 raw SAR detection inside their strict buffer."""
    from rasterio.windows import from_bounds

    detectable = 0
    with rasterio.open(n4_detect_count_raster) as src:
        for _, prow in prec_metric.iterrows():
            buf_m = approx_buffer_m if prow["precision"] == "approximate" else exact_buffer_m
            geom_buf = prow.geometry.buffer(buf_m)
            minx, miny, maxx, maxy = geom_buf.bounds
            if (
                maxx <= src.bounds.left
                or minx >= src.bounds.right
                or maxy <= src.bounds.bottom
                or miny >= src.bounds.top
            ):
                continue
            win = from_bounds(minx, miny, maxx, maxy, transform=src.transform)
            col_off = max(0, int(np.floor(win.col_off)))
            row_off = max(0, int(np.floor(win.row_off)))
            col_end = min(src.width, int(np.ceil(win.col_off + win.width)))
            row_end = min(src.height, int(np.ceil(win.row_off + win.height)))
            if col_end <= col_off or row_end <= row_off:
                continue
            clamped = rasterio.windows.Window(
                col_off=col_off,
                row_off=row_off,
                width=col_end - col_off,
                height=row_end - row_off,
            )
            arr = src.read(1, window=clamped)
            if int(np.max(arr)) > 0:
                detectable += 1
    return detectable


def validate_hotspots_against_bpbd(
    hotspots_wgs84: gpd.GeoDataFrame,
    bpbd_events_csv: Path,
    *,
    admin_villages_gpkg: Path | None = None,
    admin_villages_layer: str = "adm4_villages",
    n4_detect_count_raster: Path | None = None,
    metric_epsg: int = 32748,
    exact_buffer_m: float = 100.0,
    approx_buffer_m: float = 250.0,
    village_context_buffer_m: float = 1000.0,
    recall_target: float = 0.70,
    precision_target: float = 0.65,
    cropland_fpr_target: float = 0.15,
    temporal_coverage_note: str | None = None,
) -> BpbdValidationSummary:
    """Evaluate candidate hotspots against verified BPBD D-10 events (PRD v1.1 §9.2 & ADR-039)."""
    if not bpbd_events_csv.is_file():
        raise FileNotFoundError(f"Berkas validasi BPBD D-10 tidak ditemukan: {bpbd_events_csv}")

    precise_rows: list[dict[str, Any]] = []
    all_verified_rows: list[dict[str, Any]] = []
    event_years: set[int] = set()
    with bpbd_events_csv.open("r", encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            if str(row.get("verification_status", "")).strip().lower() != "verified":
                continue
            try:
                lon = float(row["lon"])
                lat = float(row["lat"])
            except (KeyError, TypeError, ValueError):
                continue
            prec = str(row.get("location_precision", "")).strip().lower()
            admin_code = str(row.get("admin_code", "")).strip()
            ev_start = str(row.get("event_start", "")).strip()
            time_prec = str(row.get("time_precision", "")).strip().lower()
            if len(ev_start) >= 4 and ev_start[:4].isdigit() and time_prec != "unknown":
                event_years.add(int(ev_start[:4]))
            rec = {"precision": prec, "admin_code": admin_code, "geometry": Point(lon, lat)}
            all_verified_rows.append(rec)
            if prec in {"exact", "street", "approximate"}:
                precise_rows.append(rec)

    resolved_temporal_note = temporal_coverage_note
    if resolved_temporal_note is None and event_years:
        min_y, max_y = min(event_years), max(event_years)
        resolved_temporal_note = (
            f"Catatan kejadian ber-tanggal pada arsip BPBD D-10 mencakup tahun {min_y}-{max_y}; "
            "deteksi SAR di luar rentang arsip laporan (mis. banjir 2017-2022) dapat tampak "
            "belum terkoroborasi hingga arsip historis BPBD lengkap tersedia."
        )

    use_village_polys = admin_villages_gpkg is not None and admin_villages_gpkg.is_file()
    corrob_mode = "official_village_polygons" if use_village_polys else "centroid_buffer"

    if hotspots_wgs84.empty or not all_verified_rows:
        return BpbdValidationSummary(
            bpbd_total_verified=len(all_verified_rows),
            bpbd_precise_verified=len(precise_rows),
            recalled_precise_events=0,
            recall_precise=0.0 if precise_rows else None,
            settlement_mixed_polygons=0,
            supported_settlement_mixed_polygons=0,
            precision_settlement_mixed=None,
            f1_settlement_mixed=None,
            cropland_polygons=0,
            cropland_uncorroborated_polygons=0,
            cropland_fpr=None,
            recall_target=recall_target,
            precision_target=precision_target,
            cropland_fpr_target=cropland_fpr_target,
            meets_v1_validated_targets=False,
            recommended_validation_status="unvalidated",
            recommended_methodology_version="v1-candidate",
            corroboration_mode=corrob_mode,
            affected_village_polygon_count=0,
            evaluated_within_admin_boundary=use_village_polys,
            out_of_boundary_polygons_excluded=0,
            sar_detectable_precise_events=None,
            recall_sar_detectable=None,
            temporal_coverage_note=resolved_temporal_note,
        )

    hs_metric = hotspots_wgs84.to_crs(epsg=metric_epsg).reset_index(drop=True)
    all_bpbd_metric = gpd.GeoDataFrame(
        all_verified_rows, geometry="geometry", crs="EPSG:4326"
    ).to_crs(epsg=metric_epsg)
    hs_geoms = hs_metric.geometry.tolist()
    for g in hs_geoms:
        if g is not None and not g.is_empty:
            shapely_prepare(g)
    hs_sindex = hs_metric.sindex

    # 1. Recall on precise BPBD points (exact/street <= 100 m, approximate <= 250 m per ADR-039)
    recalled_precise = 0
    sar_detectable_count: int | None = None
    recall_sar_det: float | None = None
    if precise_rows:
        prec_metric = gpd.GeoDataFrame(precise_rows, geometry="geometry", crs="EPSG:4326").to_crs(
            epsg=metric_epsg
        )
        for _, prow in prec_metric.iterrows():
            buf = approx_buffer_m if prow["precision"] == "approximate" else exact_buffer_m
            buf_geom = prow.geometry.buffer(buf)
            cand_idx = list(hs_sindex.intersection(buf_geom.bounds))
            if any(hs_geoms[idx].intersects(buf_geom) for idx in cand_idx):
                recalled_precise += 1
        recall_val: float | None = round(recalled_precise / len(precise_rows), 4)
        if n4_detect_count_raster is not None and n4_detect_count_raster.is_file():
            sar_detectable_count = _count_sar_detectable_precise_points(
                prec_metric,
                n4_detect_count_raster,
                exact_buffer_m=exact_buffer_m,
                approx_buffer_m=approx_buffer_m,
            )
            if sar_detectable_count > 0:
                recall_sar_det = round(min(1.0, recalled_precise / sar_detectable_count), 4)
    else:
        recall_val = None

    # 2. Corroboration zone from verified BPBD events
    corrob_geoms: list[Any] = []
    affected_village_count = 0
    vill_geoms_all: list[Any] | None = None
    vill_sindex_all: Any = None
    if use_village_polys and admin_villages_gpkg is not None:
        vill_gdf = (
            _read_gpkg_with_fallback(admin_villages_gpkg, preferred_layer=admin_villages_layer)
            .to_crs(epsg=metric_epsg)
            .reset_index(drop=True)
        )
        vill_geoms_all = vill_gdf.geometry.tolist()
        for vg in vill_geoms_all:
            if vg is not None and not vg.is_empty:
                shapely_prepare(vg)
        vill_sindex_all = vill_gdf.sindex

        code_col = "code" if "code" in vill_gdf.columns else None
        code_to_geom: dict[str, Any] = {}
        if code_col is not None:
            for idx, vrow in vill_gdf.iterrows():
                cval = str(vrow[code_col]).strip()
                vg = vill_geoms_all[idx]
                if cval and vg is not None and not vg.is_empty:
                    code_to_geom[cval] = vg
        matched_village_keys: set[str] = set()

        for _, row in all_bpbd_metric.iterrows():
            prec = row["precision"]
            if prec in {"exact", "street"}:
                corrob_geoms.append(row.geometry.buffer(exact_buffer_m))
                continue
            if prec == "approximate":
                corrob_geoms.append(row.geometry.buffer(approx_buffer_m))
                continue
            # Village-level record: join onto exact official village polygon
            vgeom = code_to_geom.get(str(row.get("admin_code") or "").strip())
            vkey = str(row.get("admin_code") or "").strip() if vgeom is not None else ""
            if vgeom is None:
                cand_idx = list(vill_sindex_all.intersection(row.geometry.bounds))
                for idx in cand_idx:
                    cand_geom = vill_geoms_all[idx]
                    if cand_geom is not None and cand_geom.intersects(row.geometry):
                        vgeom = cand_geom
                        vkey = f"idx:{idx}"
                        break
            if vgeom is not None:
                if vkey not in matched_village_keys:
                    matched_village_keys.add(vkey)
                    corrob_geoms.append(vgeom)
            else:
                corrob_geoms.append(row.geometry.buffer(village_context_buffer_m))
        affected_village_count = len(matched_village_keys)
    else:
        corrob_geoms = [
            row.geometry.buffer(
                exact_buffer_m
                if row["precision"] in {"exact", "street"}
                else approx_buffer_m
                if row["precision"] == "approximate"
                else village_context_buffer_m
            )
            for _, row in all_bpbd_metric.iterrows()
        ]

    for cg in corrob_geoms:
        if cg is not None and not cg.is_empty:
            shapely_prepare(cg)
    corrob_sindex = gpd.GeoSeries(corrob_geoms, crs=f"EPSG:{metric_epsg}").sindex

    sm_total = 0
    sm_supported = 0
    crop_total = 0
    crop_uncorrob = 0
    out_of_boundary = 0

    for idx_h, hrow in hs_metric.iterrows():
        hgeom = hs_geoms[idx_h]
        if hgeom is None or hgeom.is_empty:
            continue
        hbounds = hgeom.bounds
        if vill_sindex_all is not None and vill_geoms_all is not None:
            v_cand = list(vill_sindex_all.intersection(hbounds))
            if not any(vill_geoms_all[vi].intersects(hgeom) for vi in v_cand):
                out_of_boundary += 1
                continue
        fs = float(hrow.get("frac_settlement") or 0.0)
        fc = float(hrow.get("frac_cropland") or 0.0)
        fa = float(hrow.get("frac_aquaculture") or 0.0)
        c_cand = list(corrob_sindex.intersection(hbounds))
        is_supported = any(corrob_geoms[ci].intersects(hgeom) for ci in c_cand)
        if fs >= 0.15:
            sm_total += 1
            if is_supported:
                sm_supported += 1
        elif fc >= 0.50 and fa < 0.30:
            crop_total += 1
            if not is_supported:
                crop_uncorrob += 1

    precision_val = round(sm_supported / sm_total, 4) if sm_total > 0 else None
    if recall_val is not None and precision_val is not None and (recall_val + precision_val) > 0:
        f1_val: float | None = round(
            2.0 * recall_val * precision_val / (recall_val + precision_val), 4
        )
    else:
        f1_val = None
    crop_fpr = round(crop_uncorrob / crop_total, 4) if crop_total > 0 else None

    meets_targets = (
        recall_val is not None
        and recall_val >= recall_target
        and precision_val is not None
        and precision_val >= precision_target
        and (crop_fpr is None or crop_fpr <= cropland_fpr_target)
    )

    return BpbdValidationSummary(
        bpbd_total_verified=len(all_verified_rows),
        bpbd_precise_verified=len(precise_rows),
        recalled_precise_events=recalled_precise,
        recall_precise=recall_val,
        settlement_mixed_polygons=sm_total,
        supported_settlement_mixed_polygons=sm_supported,
        precision_settlement_mixed=precision_val,
        f1_settlement_mixed=f1_val,
        cropland_polygons=crop_total,
        cropland_uncorroborated_polygons=crop_uncorrob,
        cropland_fpr=crop_fpr,
        recall_target=recall_target,
        precision_target=precision_target,
        cropland_fpr_target=cropland_fpr_target,
        meets_v1_validated_targets=meets_targets,
        recommended_validation_status="validated" if meets_targets else "unvalidated",
        recommended_methodology_version="v1-validated" if meets_targets else "v1-candidate",
        corroboration_mode=corrob_mode,
        affected_village_polygon_count=affected_village_count,
        evaluated_within_admin_boundary=use_village_polys,
        out_of_boundary_polygons_excluded=out_of_boundary,
        sar_detectable_precise_events=sar_detectable_count,
        recall_sar_detectable=recall_sar_det,
        temporal_coverage_note=resolved_temporal_note,
    )
