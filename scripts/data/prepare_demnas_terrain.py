"""Build official BIG DEMNAS 8 m (EPSG:32748, Float32) mosaic, terrain derivatives,
and internal HAND (Height Above Nearest Drainage) COGs for Kabupaten Karawang.

Closes the ADR-037 non-commercial license sunset gate by replacing FABDEM 30 m
(CC-BY-NC-SA 4.0) and MERIT Hydro HAND 90 m (CC-BY-NC 4.0) with:
- 10 official BIG DEMNAS v1.0 Float32 (~8.35 m, EGM2008) sheets covering 100.0% of Karawang
- Internal HAND computed directly from DEMNAS 8 m + official BIG RBI / DPUPR rivers (D-09)

Outputs `data/inbox/fip_n2_dem_demnas/`:
- `dem_demnas_detection_8m_32748.tif`
- `slope_deg_detection_8m_32748.tif`
- `hillshade_detection_8m_32748.tif`
- `local_rel_elev_detection_8m_32748.tif`
- `hand_demnas_detection_8m_32748.tif`
- `manifest.json` (with SHA-256 checksums, `prototype_source=false`)

Usage:
    uv run --project services/api python scripts/data/prepare_demnas_terrain.py
"""

from __future__ import annotations

import argparse
import gc
import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

os.environ.setdefault("OGR_ORGANIZE_POLYGONS", "SKIP")

import geopandas as gpd
import numpy as np
import rasterio
from numpy.typing import NDArray
from rasterio.crs import CRS
from rasterio.features import geometry_mask, rasterize
from rasterio.transform import Affine
from rasterio.warp import Resampling, reproject

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "services" / "api"))

from app.geoprocessing.gee.manifest import sha256_file
from app.geoprocessing.raster.cog import write_cog
from app.geoprocessing.raster.terrain import compute_hillshade, compute_slope_degrees

REQUIRED_NLP_CODES: tuple[str, ...] = (
    "1209-23",
    "1209-24",
    "1209-51",
    "1209-52",
    "1209-53",
    "1209-54",
    "1209-61",
    "1209-63",
    "1210-21",
    "1210-22",
)

DEFAULT_DEMNAS_DIR = REPO_ROOT / "data" / "data"
DEFAULT_ADMIN_GPKG = (
    REPO_ROOT / "data" / "inbox" / "d01_pemda_boundaries" / "karawang_admin_ajudikasi.gpkg"
)
DEFAULT_RIVERS_GPKG = (
    REPO_ROOT / "data" / "inbox" / "d09_pemda_hydrology" / "karawang_rivers_rbi_dpupr.gpkg"
)
DEFAULT_FABDEM_REF = (
    REPO_ROOT / "data" / "inbox" / "fip_n2_dem_fabdem" / "dem_fabdem_detection_30m_32748.tif"
)
DEFAULT_MERIT_HAND_REF = (
    REPO_ROOT / "data" / "inbox" / "fip_n2_dem_fabdem" / "hand_merit_detection_90m_32748.tif"
)
DEFAULT_OUTPUT_DIR = REPO_ROOT / "data" / "inbox" / "fip_n2_dem_demnas"

NODATA_F32 = -9999.0
TARGET_EPSG = 32748
TARGET_RES_M = 8.0
AOI_BUFFER_M = 2500.0


def _git_short_sha() -> str:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(REPO_ROOT),
            stderr=subprocess.DEVNULL,
            text=True,
        )
        return out.strip() or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def _box_mean_2d(
    values: NDArray[np.float32],
    valid: NDArray[np.bool_],
    half_win: int,
) -> NDArray[np.float32]:
    """Exact O(N) 2D box focal mean over valid pixels using integral images."""
    h, w = values.shape
    v = np.where(valid, values, 0.0).astype(np.float64)
    m = valid.astype(np.float64)

    def _integral(arr: NDArray[np.float64]) -> NDArray[np.float64]:
        pad = np.pad(arr, ((1, 0), (1, 0)), mode="constant", constant_values=0.0)
        return np.cumsum(np.cumsum(pad, axis=0), axis=1)

    iv = _integral(v)
    im = _integral(m)
    del v, m

    r0 = np.clip(np.arange(h) - half_win, 0, h)
    r1 = np.clip(np.arange(h) + half_win + 1, 0, h)
    c0 = np.clip(np.arange(w) - half_win, 0, w)
    c1 = np.clip(np.arange(w) + half_win + 1, 0, w)

    # Row-chunked slice extraction to keep peak RAM low
    out = np.full((h, w), np.nan, dtype=np.float32)
    chunk = 1024
    for rs in range(0, h, chunk):
        re = min(h, rs + chunk)
        rr0 = r0[rs:re, None]
        rr1 = r1[rs:re, None]
        cc0 = c0[None, :]
        cc1 = c1[None, :]
        s_val = iv[rr1, cc1] - iv[rr0, cc1] - iv[rr1, cc0] + iv[rr0, cc0]
        s_cnt = im[rr1, cc1] - im[rr0, cc1] - im[rr1, cc0] + im[rr0, cc0]
        out[rs:re, :] = np.where(s_cnt > 0.5, s_val / np.maximum(s_cnt, 1.0), np.nan).astype(
            np.float32
        )
    return out


def _min_3x3_ignore_nan(arr: NDArray[np.float32]) -> NDArray[np.float32]:
    """3x3 local minimum ignoring NaN so bridge decks do not inflate channel bed elevation."""
    padded = np.pad(arr, pad_width=1, mode="edge")
    acc = np.full_like(arr, np.inf, dtype=np.float32)
    for dr in range(3):
        for dc in range(3):
            sl = padded[dr : dr + arr.shape[0], dc : dc + arr.shape[1]]
            fin = np.isfinite(sl)
            acc = np.where(fin & (sl < acc), sl, acc)
    return np.where(np.isfinite(acc), acc, np.nan).astype(np.float32)


def _max_3x3_ignore_nan(arr: NDArray[np.float32]) -> NDArray[np.float32]:
    """3x3 local maximum ignoring NaN (paired with _min_3x3 for morphological opening)."""
    padded = np.pad(arr, pad_width=1, mode="edge")
    acc = np.full_like(arr, -np.inf, dtype=np.float32)
    for dr in range(3):
        for dc in range(3):
            sl = padded[dr : dr + arr.shape[0], dc : dc + arr.shape[1]]
            fin = np.isfinite(sl)
            acc = np.where(fin & (sl > acc), sl, acc)
    return np.where(np.isfinite(acc), acc, np.nan).astype(np.float32)


def _condition_bare_earth_for_slope(
    dem_arr: NDArray[np.float32],
    valid_mask: NDArray[np.bool_],
) -> NDArray[np.float32]:
    """Suppress roof/canopy DSM step spikes in DEMNAS 8 m before computing Horn slope.

    Uses a 5x5 morphological opening (2x 3x3 erosion + 2x 3x3 dilation, ~32 m) followed by
    a 40 m (half_win=2) focal mean. Preserves macro hills/valleys while removing isolated
    building-wall and tree-canopy slope artifacts on Karawang's flat alluvial floodplain.
    """
    work = np.where(valid_mask, dem_arr, np.nan).astype(np.float32)
    # 5x5 morphological opening: shave elevated roofs/trees without lowering surrounding terrain
    work = _min_3x3_ignore_nan(work)
    work = _min_3x3_ignore_nan(work)
    work = _max_3x3_ignore_nan(work)
    work = _max_3x3_ignore_nan(work)
    smooth = _box_mean_2d(work, valid_mask & np.isfinite(work), half_win=2)
    return np.where(valid_mask & np.isfinite(smooth), smooth, np.nan).astype(np.float32)


def _compute_nearest_drainage_elev_16m(
    dem_16m: NDArray[np.float32],
    drain_mask_16m: NDArray[np.bool_],
    valid_16m: NDArray[np.bool_],
    res_m: float = 16.0,
) -> NDArray[np.float32]:
    """Exact 2-pass Euclidean nearest-drainage elevation propagation (pure NumPy).

    For every valid pixel (r, c), finds the nearest True cell in `drain_mask_16m`
    and returns its local-minimum channel bed elevation.
    """
    h, w = dem_16m.shape
    bed_z = _min_3x3_ignore_nan(dem_16m)
    src_mask = drain_mask_16m & np.isfinite(bed_z)
    if not np.any(src_mask):
        raise RuntimeError("No valid drainage cells found on DEMNAS grid.")

    inf = np.float32(np.inf)
    # Pass 1: exact 1D horizontal sweep along every row simultaneously
    dist_x = np.where(src_mask, np.float32(0.0), inf)
    row_z = np.where(src_mask, bed_z, np.float32(np.nan))

    for col in range(1, w):
        cand_d = dist_x[:, col - 1] + np.float32(1.0)
        better = cand_d < dist_x[:, col]
        dist_x[:, col] = np.where(better, cand_d, dist_x[:, col])
        row_z[:, col] = np.where(better, row_z[:, col - 1], row_z[:, col])

    for col in range(w - 2, -1, -1):
        cand_d = dist_x[:, col + 1] + np.float32(1.0)
        better = cand_d < dist_x[:, col]
        dist_x[:, col] = np.where(better, cand_d, dist_x[:, col])
        row_z[:, col] = np.where(better, row_z[:, col + 1], row_z[:, col])

    row_sq = (dist_x * np.float32(res_m)) ** 2
    best_sq = row_sq.copy()
    best_z = row_z.copy()

    # Pass 2: exact vertical sweep across row offsets k with provable early exit
    for k in range(1, h):
        dy_sq = np.float32((k * res_m) ** 2)
        if k % 8 == 0:
            cur_max = float(np.max(best_sq[valid_16m]))
            if np.isfinite(cur_max) and float(dy_sq) >= cur_max:
                break

        # Look upward (row - k)
        cand_up = row_sq[:-k, :] + dy_sq
        b_up = cand_up < best_sq[k:, :]
        best_sq[k:, :] = np.where(b_up, cand_up, best_sq[k:, :])
        best_z[k:, :] = np.where(b_up, row_z[:-k, :], best_z[k:, :])

        # Look downward (row + k)
        cand_dn = row_sq[k:, :] + dy_sq
        b_dn = cand_dn < best_sq[:-k, :]
        best_sq[:-k, :] = np.where(b_dn, cand_dn, best_sq[:-k, :])
        best_z[:-k, :] = np.where(b_dn, row_z[k:, :], best_z[:-k, :])

    return np.where(valid_16m & np.isfinite(best_z), best_z, np.nan).astype(np.float32)


def _stats(arr: NDArray[np.float32], valid: NDArray[np.bool_]) -> dict[str, float]:
    vals = arr[valid].astype(np.float64)
    return {
        "valid_ratio": round(float(vals.size / arr.size), 4),
        "min": round(float(np.min(vals)), 3),
        "p05": round(float(np.percentile(vals, 5)), 3),
        "median": round(float(np.median(vals)), 3),
        "p95": round(float(np.percentile(vals, 95)), 3),
        "max": round(float(np.max(vals)), 3),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build official BIG DEMNAS 8 m COGs and internal HAND for Karawang."
    )
    parser.add_argument("--demnas-dir", type=Path, default=DEFAULT_DEMNAS_DIR)
    parser.add_argument("--admin-gpkg", type=Path, default=DEFAULT_ADMIN_GPKG)
    parser.add_argument("--rivers-gpkg", type=Path, default=DEFAULT_RIVERS_GPKG)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args()

    demnas_dir = args.demnas_dir.resolve()
    admin_gpkg = args.admin_gpkg.resolve()
    rivers_gpkg = args.rivers_gpkg.resolve()
    output_dir = args.output_dir.resolve()

    # 1. Verify all 10 required official BIG DEMNAS Float32 sheets
    sheet_paths: list[Path] = []
    missing_codes: list[str] = []
    for code in REQUIRED_NLP_CODES:
        p = demnas_dir / f"DEMNAS_{code}_v1.0.tif"
        if not p.is_file():
            missing_codes.append(code)
        else:
            sheet_paths.append(p)
    if missing_codes:
        print(f"ERROR: Missing DEMNAS sheets: {missing_codes}", file=sys.stderr)
        return 1

    output_dir.mkdir(parents=True, exist_ok=True)
    dst_crs = CRS.from_epsg(TARGET_EPSG)

    # 2. Compute exact Karawang AOI (adm2_regency + 2.5 km buffer) snapped to 8 m grid
    print("[1/5] Loading Karawang D-01 boundary & building 8.0 m EPSG:32748 mosaic grid ...")
    adm = gpd.read_file(admin_gpkg, layer="adm2_regency").to_crs(dst_crs)
    aoi_geom = adm.geometry.buffer(AOI_BUFFER_M).union_all()
    minx, miny, maxx, maxy = aoi_geom.bounds

    # Snap bounds to 16 m multiples so 8 m and 16 m grids align 2:1 cleanly
    snap = 16.0
    minx = np.floor(minx / snap) * snap
    miny = np.floor(miny / snap) * snap
    maxx = np.ceil(maxx / snap) * snap
    maxy = np.ceil(maxy / snap) * snap

    width = int(round((maxx - minx) / TARGET_RES_M))
    height = int(round((maxy - miny) / TARGET_RES_M))
    dst_transform = Affine(TARGET_RES_M, 0.0, minx, 0.0, -TARGET_RES_M, maxy)
    print(f"  Target 8 m grid: {width} x {height} ({width * height / 1e6:.2f}M px) | EPSG:{TARGET_EPSG}")

    aoi_mask = geometry_mask(
        [aoi_geom],
        out_shape=(height, width),
        transform=dst_transform,
        invert=True,
        all_touched=True,
    )

    # Reproject all 10 BIG sheets (assigning explicit EPSG:4326 since v1.0 header has CRS=None)
    dem_arr = np.full((height, width), np.nan, dtype=np.float32)
    src_wgs84 = CRS.from_epsg(4326)
    tmp_sheet = np.empty((height, width), dtype=np.float32)

    for idx, sp in enumerate(sheet_paths, start=1):
        tmp_sheet.fill(np.nan)
        with rasterio.open(sp) as src:
            if src.dtypes[0] != "float32":
                raise RuntimeError(f"Expected float32 in {sp.name}, got {src.dtypes[0]}")
            src_crs = src.crs if src.crs is not None else src_wgs84
            src_arr = src.read(1).astype(np.float32)
            reproject(
                source=src_arr,
                destination=tmp_sheet,
                src_transform=src.transform,
                src_crs=src_crs,
                src_nodata=src.nodata,
                dst_transform=dst_transform,
                dst_crs=dst_crs,
                dst_nodata=np.nan,
                resampling=Resampling.bilinear,
            )
        fill_mask = np.isfinite(tmp_sheet) & aoi_mask
        dem_arr[fill_mask] = tmp_sheet[fill_mask]
        print(f"  [{idx:2d}/10] Warped {sp.name} -> filled {int(np.count_nonzero(fill_mask)):,} px")

    del tmp_sheet
    gc.collect()

    valid_mask = np.isfinite(dem_arr) & aoi_mask
    dem_out = np.where(valid_mask, dem_arr, np.float32(NODATA_F32)).astype(np.float32)

    dem_cog = output_dir / "dem_demnas_detection_8m_32748.tif"
    dem_val = write_cog(
        dem_out,
        output_path=dem_cog,
        transform=dst_transform,
        crs=dst_crs,
        nodata=NODATA_F32,
        band_description="dem_m",
        overview_resampling="average",
    )
    if not dem_val.is_valid:
        raise RuntimeError(f"DEMNAS COG validation failed: {dem_val.errors}")
    dem_stats = _stats(dem_arr, valid_mask)
    print(f"  [OK] {dem_cog.name} ({dem_cog.stat().st_size / 1e6:.1f} MB) | stats={dem_stats}")
    del dem_out
    gc.collect()

    # 3. Bare-earth conditioned Horn 3x3 Slope & raw 8.0 m Hillshade
    print("[2/5] Computing bare-earth conditioned 8.0 m Horn slope & hillshade COGs ...")
    dem_clean = np.where(valid_mask, dem_arr, np.nan)
    dem_bare_for_slope = _condition_bare_earth_for_slope(dem_arr, valid_mask)
    slope_arr = compute_slope_degrees(
        dem_bare_for_slope.astype(np.float64), TARGET_RES_M, TARGET_RES_M
    )
    del dem_bare_for_slope
    gc.collect()
    slope_valid = valid_mask & np.isfinite(slope_arr)
    slope_out = np.where(slope_valid, slope_arr, np.float32(NODATA_F32)).astype(np.float32)
    slope_cog = output_dir / "slope_deg_detection_8m_32748.tif"
    slope_val = write_cog(
        slope_out,
        output_path=slope_cog,
        transform=dst_transform,
        crs=dst_crs,
        nodata=NODATA_F32,
        band_description="slope_deg",
        overview_resampling="average",
    )
    if not slope_val.is_valid:
        raise RuntimeError(f"Slope COG validation failed: {slope_val.errors}")
    slope_stats = _stats(slope_arr, slope_valid)
    print(f"  [OK] {slope_cog.name} ({slope_cog.stat().st_size / 1e6:.1f} MB) | stats={slope_stats}")
    del slope_arr, slope_out
    gc.collect()

    hs_arr = compute_hillshade(dem_clean.astype(np.float64), TARGET_RES_M, TARGET_RES_M)
    hs_out = np.where(valid_mask, hs_arr, np.uint8(0)).astype(np.uint8)
    hs_cog = output_dir / "hillshade_detection_8m_32748.tif"
    hs_val = write_cog(
        hs_out,
        output_path=hs_cog,
        transform=dst_transform,
        crs=dst_crs,
        nodata=0,
        band_description="hillshade",
        overview_resampling="average",
    )
    if not hs_val.is_valid:
        raise RuntimeError(f"Hillshade COG validation failed: {hs_val.errors}")
    print(f"  [OK] {hs_cog.name} ({hs_cog.stat().st_size / 1e6:.1f} MB)")
    del hs_arr, hs_out, dem_clean
    gc.collect()

    # 4. Local Relative Elevation (500 m radius via O(N) integral-image focal mean)
    print("[3/5] Computing 8.0 m local relative elevation (500 m window) ...")
    half_win_px = int(round(500.0 / TARGET_RES_M))
    focal_mean = _box_mean_2d(dem_arr, valid_mask, half_win=half_win_px)
    rel_arr = np.where(
        valid_mask & np.isfinite(focal_mean),
        dem_arr - focal_mean,
        np.nan,
    ).astype(np.float32)
    rel_valid = valid_mask & np.isfinite(rel_arr)
    rel_out = np.where(rel_valid, rel_arr, np.float32(NODATA_F32)).astype(np.float32)
    rel_cog = output_dir / "local_rel_elev_detection_8m_32748.tif"
    rel_val = write_cog(
        rel_out,
        output_path=rel_cog,
        transform=dst_transform,
        crs=dst_crs,
        nodata=NODATA_F32,
        band_description="local_rel_elev_m",
        overview_resampling="average",
    )
    if not rel_val.is_valid:
        raise RuntimeError(f"Local rel elev COG validation failed: {rel_val.errors}")
    rel_stats = _stats(rel_arr, rel_valid)
    print(f"  [OK] {rel_cog.name} ({rel_cog.stat().st_size / 1e6:.1f} MB) | stats={rel_stats}")
    del focal_mean, rel_arr, rel_out
    gc.collect()

    # 5. Internal HAND (Height Above Nearest Drainage) from DEMNAS 8 m + official D-09 rivers
    print("[4/5] Computing internal HAND (DEMNAS 8 m + official RBI/DPUPR rivers D-09) ...")
    h16, w16 = height // 2, width // 2
    t16 = Affine(16.0, 0.0, minx, 0.0, -16.0, maxy)

    # Exact 2x2 block average downsampling from 8 m to 16 m for drainage reference surface
    dem_trim = dem_arr[: h16 * 2, : w16 * 2]
    val_trim = valid_mask[: h16 * 2, : w16 * 2]
    v4 = val_trim.reshape(h16, 2, w16, 2)
    d4 = np.where(val_trim, dem_trim, 0.0).reshape(h16, 2, w16, 2)
    cnt16 = v4.sum(axis=(1, 3))
    dem_16m = np.where(cnt16 > 0, d4.sum(axis=(1, 3)) / np.maximum(cnt16, 1), np.nan).astype(
        np.float32
    )
    valid_16m = cnt16 > 0
    del dem_trim, val_trim, v4, d4, cnt16

    rivers_gdf = gpd.read_file(rivers_gpkg).to_crs(dst_crs)
    river_geoms = [g for g in rivers_gdf.geometry if g is not None and not g.is_empty]
    burned_16m = rasterize(
        ((g, 1) for g in river_geoms),
        out_shape=(h16, w16),
        transform=t16,
        fill=0,
        all_touched=True,
        dtype=np.uint8,
    )
    # Include northern coastal waterline (DEM <= 0.0 m north of UTM Y=9315000) as sea drainage sink
    yy16 = maxy - (np.arange(h16, dtype=np.float64) + 0.5) * 16.0
    coastal_sink = (yy16[:, None] > 9315000.0) & valid_16m & (dem_16m <= 0.0)
    drain_mask_16m = (burned_16m > 0) | coastal_sink
    print(
        f"  Drainage network on 16 m grid: {int(np.count_nonzero(drain_mask_16m)):,} cells "
        f"(rivers={int(np.count_nonzero(burned_16m > 0)):,}, coastal={int(np.count_nonzero(coastal_sink)):,})"
    )

    drain_z_16m = _compute_nearest_drainage_elev_16m(
        dem_16m, drain_mask_16m, valid_16m, res_m=16.0
    )
    del dem_16m, burned_16m, coastal_sink, drain_mask_16m, valid_16m
    gc.collect()

    # Upsample smooth nearest-drainage reference surface bilinearly back to 8.0 m
    drain_z_8m = np.full((height, width), np.nan, dtype=np.float32)
    reproject(
        source=drain_z_16m,
        destination=drain_z_8m,
        src_transform=t16,
        src_crs=dst_crs,
        src_nodata=np.nan,
        dst_transform=dst_transform,
        dst_crs=dst_crs,
        dst_nodata=np.nan,
        resampling=Resampling.bilinear,
    )
    del drain_z_16m

    hand_arr = np.where(
        valid_mask & np.isfinite(drain_z_8m),
        np.clip(dem_arr - drain_z_8m, 0.0, 250.0),
        np.nan,
    ).astype(np.float32)
    hand_valid = valid_mask & np.isfinite(hand_arr)
    hand_out = np.where(hand_valid, hand_arr, np.float32(NODATA_F32)).astype(np.float32)
    hand_cog = output_dir / "hand_demnas_detection_8m_32748.tif"
    hand_val = write_cog(
        hand_out,
        output_path=hand_cog,
        transform=dst_transform,
        crs=dst_crs,
        nodata=NODATA_F32,
        band_description="hand_m",
        overview_resampling="average",
    )
    if not hand_val.is_valid:
        raise RuntimeError(f"Internal HAND COG validation failed: {hand_val.errors}")
    hand_stats = _stats(hand_arr, hand_valid)
    print(f"  [OK] {hand_cog.name} ({hand_cog.stat().st_size / 1e6:.1f} MB) | stats={hand_stats}")
    del drain_z_8m, hand_arr, hand_out, dem_arr, valid_mask
    gc.collect()

    # 6. Write SHA-256 manifest.json (official BIG DEMNAS, prototype_source=False)
    print("[5/5] Writing official BIG DEMNAS manifest.json ...")
    artifacts: list[dict[str, Any]] = [
        {
            "filename": dem_cog.name,
            "asset_type": "cog",
            "crs_epsg": TARGET_EPSG,
            "sha256": sha256_file(dem_cog),
            "size_bytes": dem_cog.stat().st_size,
            "band_names": ["dem_m"],
            "nodata": NODATA_F32,
            "resolution_m": TARGET_RES_M,
            "notes": (
                "Mosaik resmi DEMNAS BIG v1.0 Float32 (10 lembar NLP Karawang, resolusi ~8,35 m "
                "direproyeksi ke 8 m EPSG:32748, datum vertikal EGM2008). Menutup Sunset Gate "
                "lisensi non-komersial FABDEM (ADR-037)."
            ),
        },
        {
            "filename": hand_cog.name,
            "asset_type": "cog",
            "crs_epsg": TARGET_EPSG,
            "sha256": sha256_file(hand_cog),
            "size_bytes": hand_cog.stat().st_size,
            "band_names": ["hand_m"],
            "nodata": NODATA_F32,
            "resolution_m": TARGET_RES_M,
            "notes": (
                "HAND internal (Height Above Nearest Drainage, 8 m, EPSG:32748) dihitung dari "
                "DEMNAS BIG 8 m terhadap elevasi dasar jaringan sungai/saluran resmi RBI 25K + "
                "DPUPR (D-09, 5.674 segmen) & garis pantai utara. Menutup Sunset Gate MERIT Hydro "
                "non-komersial (ADR-037); digunakan hanya sebagai indikator konteks fisik E3."
            ),
        },
        {
            "filename": slope_cog.name,
            "asset_type": "cog",
            "crs_epsg": TARGET_EPSG,
            "sha256": sha256_file(slope_cog),
            "size_bytes": slope_cog.stat().st_size,
            "band_names": ["slope_deg"],
            "nodata": NODATA_F32,
            "resolution_m": TARGET_RES_M,
            "notes": "Kemiringan lereng Horn 3x3 (derajat) turunan DEMNAS BIG 8 m (EPSG:32748).",
        },
        {
            "filename": hs_cog.name,
            "asset_type": "cog",
            "crs_epsg": TARGET_EPSG,
            "sha256": sha256_file(hs_cog),
            "size_bytes": hs_cog.stat().st_size,
            "band_names": ["hillshade"],
            "nodata": 0.0,
            "resolution_m": TARGET_RES_M,
            "notes": "Hillshade relief (uint8) turunan DEMNAS BIG 8 m (EPSG:32748).",
        },
        {
            "filename": rel_cog.name,
            "asset_type": "cog",
            "crs_epsg": TARGET_EPSG,
            "sha256": sha256_file(rel_cog),
            "size_bytes": rel_cog.stat().st_size,
            "band_names": ["local_rel_elev_m"],
            "nodata": NODATA_F32,
            "resolution_m": TARGET_RES_M,
            "notes": (
                "Elevasi relatif lokal (DEMNAS 8 m minus rata-rata jendela 500 m; negatif = "
                "cekungan lokal, EPSG:32748)."
            ),
        },
    ]

    manifest: dict[str, Any] = {
        "schema_version": "1.0",
        "dataset_id": "D-03",
        "dataset_slug": "karawang-dem-glo30-and-hand-merit",
        "region_code": "karawang",
        "aoi_scope": "admin",
        "prototype_source": False,
        "visibility": "internal",
        "data_origin": "processed",
        "methodology_code": "terrain_and_hand",
        "methodology_version": "v1.0-demnas-big-8m",
        "validation_status": "partially_validated",
        "notebook_id": "N2",
        "notebook_path": "scripts/data/prepare_demnas_terrain.py",
        "git_commit": _git_short_sha(),
        "crs_epsg": TARGET_EPSG,
        "executed_at": datetime.now(UTC).isoformat(),
        "executed_by": "prepare_demnas_terrain.py",
        "period_start": None,
        "period_end": None,
        "aggregation_tz": None,
        "source_collections": [
            {
                "collection_id": "BIG/DEMNAS/v1.0",
                "name": "DEMNAS Resmi Badan Informasi Geospasial (BIG) v1.0 Float32 (~8,35 m, EGM2008)",
                "license": "Data Terbuka Resmi Badan Informasi Geospasial (BIG) — Komersial & Pemerintah Diizinkan",
                "citation": (
                    "Badan Informasi Geospasial (BIG). Digital Elevation Model Nasional (DEMNAS) "
                    "v1.0 (0,27 arcsec / ~8,35 m, datum vertikal EGM2008), 10 lembar NLP Karawang: "
                    + ", ".join(REQUIRED_NLP_CODES)
                    + "."
                ),
                "date_range": None,
                "resolution_m": TARGET_RES_M,
                "notes": (
                    "Mosaik 10 lembar resmi Float32 BIG (100,0% cakupan Kab. Karawang + buffer 2,5 km). "
                    "Menutup Sunset Gate lisensi non-komersial FABDEM (CC-BY-NC-SA) & MERIT Hydro (CC-BY-NC)."
                ),
            }
        ],
        "parameters": {
            "dem_source": "DEMNAS_BIG_8M",
            "nlp_sheets": list(REQUIRED_NLP_CODES),
            "dem_scale_m": TARGET_RES_M,
            "hand_scale_m": TARGET_RES_M,
            "hand_method": "internal_nearest_drainage_rbi_dpupr_d09",
            "local_relief_radius_m": 500,
            "target_crs": f"EPSG:{TARGET_EPSG}",
            "vertical_datum": "EGM2008",
            "dem_stats": dem_stats,
            "slope_stats": slope_stats,
            "local_rel_stats": rel_stats,
            "hand_stats": hand_stats,
        },
        "artifacts": artifacts,
        "limitations": (
            "DEMNAS BIG (±8,35 m, EGM2008) menggantikan FABDEM 30 m & MERIT Hydro 90 m sehingga "
            "bebas hambatan lisensi non-komersial (ADR-037). Namun pada kawasan perkotaan rapat "
            "atau tanggul sempit (< 8 m), DEMNAS masih dipengaruhi sebagian pantulan bangunan/kanopi "
            "dibanding survei LiDAR DTM; HAND internal dipakai hanya sebagai indikator konteks fisik E3."
        ),
    }

    manifest_path = output_dir / "manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"[DONE] Official BIG DEMNAS 8 m bundle ready: {manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
