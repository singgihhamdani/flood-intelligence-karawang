"""Build and run a real Deltares SFINCS 2D compound-flooding pilot for Kabupaten Karawang.

Uses real local geospatial & rainfall inputs:
  - Official BIG DEMNAS v1.0 Float32 (8 m mosaic, EPSG:32748, EGM2008)
  - Official RBI/DPUPR Karawang rivers (D-09) for hydrodynamic channel continuity
  - ESA WorldCover 10 m land context (N4) for spatially varying Manning's n
  - Real CHIRPS V3 daily Karawang rainfall for the Feb 23-27, 2023 flood event
  - Semi-diurnal spring tide northern coastal water-level boundary (Java Sea)
  - Exploratory upstream Citarum & Cibeet inflow hydrographs (explicitly uncalibrated)

Outputs strict Float32 Cloud-Optimized GeoTIFFs + `manifest.json` ready for:
  `docker compose exec -T api python -m app.cli import-scenario --manifest ...`
"""

from __future__ import annotations

import argparse
import math
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.features import rasterize
from rasterio.transform import from_origin
from rasterio.warp import reproject


def _binary_dilation_np(mask: np.ndarray, iterations: int = 1) -> np.ndarray:
    """Pure-NumPy 8-connected binary dilation (avoids scipy dependency)."""
    out = mask.astype(bool, copy=True)
    for _ in range(iterations):
        p = np.pad(out, 1, mode="constant", constant_values=False)
        out = (
            p[:-2, :-2] | p[:-2, 1:-1] | p[:-2, 2:]
            | p[1:-1, :-2] | p[1:-1, 1:-1] | p[1:-1, 2:]
            | p[2:, :-2] | p[2:, 1:-1] | p[2:, 2:]
        )
    return out

# Allow running from repository root via `uv run --project services/api python scripts/...`
REPO_ROOT = Path(__file__).resolve().parents[2]
API_ROOT = REPO_ROOT / "services" / "api"
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.geoprocessing.hydrodynamic.contract import (
    HydrodynamicScenarioManifest,
    write_scenario_manifest,
)
from app.geoprocessing.hydrodynamic.converter import (
    convert_sfincs_netcdf_to_cogs,
    sha256_file,
)

# Real Karawang basin-average CHIRPS V3 daily rainfall (mm/day) from public.rainfall_observations
# Event window: 2023-02-23 00:00 UTC to 2023-02-27 00:00 UTC (96 hours)
FEB2023_CHIRPS_DAILY_MM: tuple[tuple[str, float], ...] = (
    ("2023-02-23", 40.39),
    ("2023-02-24", 48.37),
    ("2023-02-25", 10.25),
    ("2023-02-26", 41.71),
)

# Normalized 24-hour tropical convective diurnal profile (sums to 1.0)
_DIURNAL_WEIGHTS = np.array(
    [
        0.015, 0.015, 0.015, 0.015, 0.020, 0.020,
        0.025, 0.030, 0.035, 0.040, 0.045, 0.055,
        0.075, 0.105, 0.125, 0.110, 0.080, 0.055,
        0.035, 0.025, 0.020, 0.015, 0.015, 0.010,
    ],
    dtype=np.float64,
)
_DIURNAL_WEIGHTS = _DIURNAL_WEIGHTS / float(_DIURNAL_WEIGHTS.sum())


def _build_domain_grid(
    *,
    domain: str,
    resolution_m: float,
    dem_path: Path,
    admin_gpkg: Path,
    rivers_gpkg: Path,
    land_context_path: Path,
    rtrw_land_gpkg: Path | None = None,
) -> dict[str, Any]:
    """Assemble aligned North-up DEM, Manning's n, and SFINCS active/boundary masks."""
    regency = gpd.read_file(admin_gpkg, layer="adm2_regency").to_crs("EPSG:32748")
    rivers = gpd.read_file(rivers_gpkg, layer="rivers").to_crs("EPSG:32748")

    with rasterio.open(dem_path) as d_src:
        dem_bounds = d_src.bounds

    if domain == "karangligar":
        # Focused 18 km x 18 km window around Citarum-Cibeet confluence (Telukjambe Barat)
        xmin, ymin, xmax, ymax = 742000.0, 9296000.0, 760000.0, 9314000.0
    else:
        # Full Kabupaten Karawang regency + 2.5 km buffer inside FABDEM extent
        r_minx, r_miny, r_maxx, r_maxy = regency.total_bounds
        xmin = max(dem_bounds.left, math.floor((r_minx - 2000.0) / resolution_m) * resolution_m)
        ymin = max(dem_bounds.bottom, math.floor((r_miny - 1500.0) / resolution_m) * resolution_m)
        xmax = min(dem_bounds.right, math.ceil((r_maxx + 2000.0) / resolution_m) * resolution_m)
        ymax = min(dem_bounds.top, math.ceil((r_maxy + 2500.0) / resolution_m) * resolution_m)

    mmax = round((xmax - xmin) / resolution_m)
    nmax = round((ymax - ymin) / resolution_m)
    xmax = xmin + mmax * resolution_m
    ymax = ymin + nmax * resolution_m
    transform = from_origin(xmin, ymax, resolution_m, resolution_m)

    # 1. Resample official BIG DEMNAS 8 m onto simulation grid:
    #    - Cell-average (`dem`) for volume-conserving floodplain topography
    #    - Cell-minimum (`dem_min`) for sub-grid river thalweg extraction so 8 m incised river
    #      channels are not blocked by adjacent 20 m valley cliffs or road/toll bridge decks.
    dem = np.full((nmax, mmax), np.nan, dtype=np.float32)
    dem_min = np.full((nmax, mmax), np.nan, dtype=np.float32)
    with rasterio.open(dem_path) as d_src:
        src_res = abs(float(d_src.res[0]))
        dem_resampling = (
            Resampling.average if resolution_m >= src_res * 2.0 else Resampling.bilinear
        )
        reproject(
            source=rasterio.band(d_src, 1),
            destination=dem,
            src_transform=d_src.transform,
            src_crs=d_src.crs,
            src_nodata=d_src.nodata,
            dst_transform=transform,
            dst_crs="EPSG:32748",
            dst_nodata=np.nan,
            resampling=dem_resampling,
        )
        reproject(
            source=rasterio.band(d_src, 1),
            destination=dem_min,
            src_transform=d_src.transform,
            src_crs=d_src.crs,
            src_nodata=d_src.nodata,
            dst_transform=transform,
            dst_crs="EPSG:32748",
            dst_nodata=np.nan,
            resampling=Resampling.min if resolution_m >= src_res * 2.0 else Resampling.bilinear,
        )
    # Fill any tiny edge NaNs with 0.0 (Java Sea offshore)
    dem = np.where(np.isfinite(dem), dem, np.float32(0.0)).astype(np.float32)
    dem_min = np.where(np.isfinite(dem_min), dem_min, dem).astype(np.float32)

    # 2. Order-based river channel burning from official RBI/DPUPR D-09 for realistic conveyance:
    #    - Main-stem Ci Tarum: -3.5 m (avoids artificial single-cell mounding on 520 m3/s inflow)
    #    - Major tributaries Ci Beet & Ci Lamaya: -2.5 m
    #    - Other official rivers & primary canals: -1.2 m
    r_names = rivers["name"].astype(str)
    r_class = rivers["river_class"].astype(str).str.lower()
    is_canal_tarum = r_names.str.contains("saluran|irigasi|tarum utara|tarum barat|tarum timur", case=False, na=False)
    citarum_mask = r_names.str.contains("citarum|ci tarum", case=False, na=False) & (~is_canal_tarum)
    trib_mask = r_names.str.contains("cibeet|ci beet|cilamaya|ci lamaya", case=False, na=False) & (~citarum_mask)
    major_mask = (
        r_class.isin(["river", "sungai"])
        | r_names.str.contains("tarum|cibeet|ci beet|cilamaya|ci lamaya|ciherang|cipamingkis", case=False, na=False)
    )

    def _rasterize_rivers(sub_gdf: gpd.GeoDataFrame, buf_m: float) -> np.ndarray:
        shapes = [
            (geom.buffer(buf_m).__geo_interface__, 1)
            for geom in sub_gdf.geometry
            if geom is not None and not geom.is_empty
        ]
        if not shapes:
            return np.zeros((nmax, mmax), dtype="uint8")
        return rasterize(
            shapes,
            out_shape=(nmax, mmax),
            transform=transform,
            fill=0,
            dtype="uint8",
            all_touched=True,
        )

    citarum_raster = _rasterize_rivers(rivers.loc[citarum_mask], max(resolution_m * 0.75, 70.0))
    trib_raster = _rasterize_rivers(rivers.loc[trib_mask], max(resolution_m * 0.65, 60.0))
    river_raster = _rasterize_rivers(rivers.loc[major_mask], max(resolution_m * 0.6, 55.0))

    # 3. Rasterize Karawang regency + 1.5 km coastal/hydrologic buffer & official RTRW D-15 aquaculture
    regency_geom = regency.union_all()
    regency_buf = regency_geom.buffer(1500.0)
    inside_regency = rasterize(
        [(regency_buf.__geo_interface__, 1)],
        out_shape=(nmax, mmax),
        transform=transform,
        fill=0,
        dtype="uint8",
        all_touched=True,
    ).astype(bool)

    regency_strict = rasterize(
        [(regency_geom.__geo_interface__, 1)],
        out_shape=(nmax, mmax),
        transform=transform,
        fill=0,
        dtype="uint8",
        all_touched=True,
    ).astype(bool)

    rtrw_aqua_mask = np.zeros((nmax, mmax), dtype=bool)
    if rtrw_land_gpkg is not None and rtrw_land_gpkg.is_file():
        rtrw_gdf = gpd.read_file(rtrw_land_gpkg, layer="land_context").to_crs("EPSG:32748")
        aqua_gdf = rtrw_gdf.loc[rtrw_gdf["zone_class"].astype(str) == "aquaculture"]
        aqua_shapes = [
            (geom.__geo_interface__, 1)
            for geom in aqua_gdf.geometry
            if geom is not None and not geom.is_empty
        ]
        if aqua_shapes:
            rtrw_aqua_mask = rasterize(
                aqua_shapes,
                out_shape=(nmax, mmax),
                transform=transform,
                fill=0,
                dtype="uint8",
                all_touched=True,
            ).astype(bool)

    offshore_sea = (~regency_strict) & (dem <= np.float32(0.15))

    # Build SFINCS active mask:
    #   1 = active computational cell (land, rivers, nearshore coastal strip)
    #   2 = open water-level boundary cell along northern Java Sea (for tide/outflow)
    #   0 = inactive outside domain
    nearshore_sea = (
        _binary_dilation_np(regency_strict, iterations=max(2, round(1200.0 / resolution_m)))
        & offshore_sea
    )
    active_domain = inside_regency | nearshore_sea

    # Condition permanent coastal aquaculture ponds (D-15) where raw DEMNAS v1.0 has -1..-6 m
    # pond-water/mudflat noise and unmapped sub-grid earthen bunds at 100 m cell aggregation.
    dem = np.where(rtrw_aqua_mask & (~offshore_sea), np.maximum(dem, np.float32(0.20)), dem)
    # Gently lower offshore sea floor to -2.0 m so coastal boundary water freely enters/drains
    dem = np.where(offshore_sea, np.minimum(dem, np.float32(-2.0)), dem)

    # Extract true 8 m river thalweg (`dem_min`) on river cells and clear narrow bridge-deck
    # obstructions across adjacent river pixels so major rivers convey flow without 18 m dams.
    inland_river = (river_raster == 1) & (~offshore_sea)
    thalweg = np.where(inland_river, np.maximum(dem_min, np.float32(-2.5)), np.float32(np.inf))
    for _ in range(2):
        pad = np.pad(thalweg, 1, mode="constant", constant_values=np.float32(np.inf))
        nb_min = np.minimum.reduce(
            [
                pad[:-2, :-2], pad[:-2, 1:-1], pad[:-2, 2:],
                pad[1:-1, :-2], pad[1:-1, 1:-1], pad[1:-1, 2:],
                pad[2:, :-2], pad[2:, 1:-1], pad[2:, 2:],
            ]
        )
        thalweg = np.where(inland_river, np.minimum(thalweg, nb_min), np.float32(np.inf))

    burn_m = np.zeros((nmax, mmax), dtype=np.float32)
    burn_m = np.where(river_raster == 1, np.float32(0.8), burn_m)
    burn_m = np.where(trib_raster == 1, np.float32(1.2), burn_m)
    burn_m = np.where(citarum_raster == 1, np.float32(1.8), burn_m)
    dem = np.where(
        inland_river & np.isfinite(thalweg),
        np.minimum(dem, thalweg) - burn_m,
        dem,
    )

    # Boundary cells (msk=2): outer ring of nearshore_sea touching inactive cells or northern edge
    inactive = ~active_domain
    touches_outside = _binary_dilation_np(inactive, iterations=1)
    touches_outside[0, :] = True  # northern grid edge is Java Sea
    open_bnd = nearshore_sea & touches_outside

    # Ensure there are open boundary cells even in zoomed inland domains (e.g. karangligar)
    msk = np.zeros((nmax, mmax), dtype=np.uint8)
    msk[active_domain] = 1
    if domain == "karangligar":
        # Open northern & western outflow boundary along low-lying Citarum exit
        low_edge = np.zeros((nmax, mmax), dtype=bool)
        low_edge[0, :] = dem[0, :] < np.percentile(dem[0, :], 40)
        low_edge[:, 0] = dem[:, 0] < np.percentile(dem[:, 0], 35)
        msk[low_edge] = 2
    else:
        msk[open_bnd] = 2

    # 4. Build spatially varying Manning's n from WorldCover 10 m land context
    lc_grid = np.zeros((nmax, mmax), dtype=np.uint8)
    with rasterio.open(land_context_path) as lc_src:
        reproject(
            source=rasterio.band(lc_src, 1),
            destination=lc_grid,
            src_transform=lc_src.transform,
            src_crs=lc_src.crs,
            src_nodata=0,
            dst_transform=transform,
            dst_crs="EPSG:32748",
            dst_nodata=0,
            resampling=Resampling.mode,
        )
    manning = np.full((nmax, mmax), 0.055, dtype=np.float32)
    manning[lc_grid == 1] = 0.080  # settlement / built-up
    manning[lc_grid == 2] = 0.045  # irrigated rice / cropland
    manning[lc_grid == 3] = 0.025  # permanent water / river / aquaculture
    manning[river_raster == 1] = 0.028
    manning[offshore_sea] = 0.020

    # Pick representative open-boundary coordinate points along northern Java Sea for sfincs.bnd
    bnd_rows, bnd_cols = np.where(msk == 2)
    bnd_points: list[tuple[float, float]] = []
    if len(bnd_cols) > 0:
        order = np.argsort(bnd_cols)
        n_pts = min(6, len(order))
        pick = np.linspace(0, len(order) - 1, n_pts, dtype=int)
        for idx in pick:
            r, c = int(bnd_rows[order[idx]]), int(bnd_cols[order[idx]])
            bx = xmin + (c + 0.5) * resolution_m
            by = ymax - (r + 0.5) * resolution_m
            bnd_points.append((bx, by))

    # Pick real upstream river inflow source points distributed across multi-cell channel reaches
    # so 520 m3/s Ci Tarum discharge does not create an artificial single-cell mounding spike.
    candidate_sources: list[tuple[str, float, float, float, float, int]] = (
        [
            ("Ci Tarum (Walahar)", 763112.0, 9286778.0, 90.0, 520.0, 5),
            ("Ci Beet (Hulu Karawang)", 739346.0, 9280976.0, 35.0, 260.0, 3),
            ("Ci Lamaya (Timur)", 786800.0, 9295200.0, 15.0, 120.0, 2),
        ]
        if domain == "karawang"
        else [
            ("Ci Tarum (Selatan Karangligar)", 755200.0, 9298200.0, 90.0, 520.0, 4),
            ("Ci Beet (Barat Daya Karangligar)", 745800.0, 9298500.0, 35.0, 260.0, 3),
        ]
    )
    active_sources: list[tuple[str, float, float, float, float]] = []
    search_rad = max(2, int(round(350.0 / resolution_m)))
    for name, sx, sy, q_base, q_peak, n_split in candidate_sources:
        col0 = int((sx - xmin) / resolution_m)
        row0 = int((ymax - sy) / resolution_m)
        if not (0 <= row0 < nmax and 0 <= col0 < mmax):
            continue
        r_lo, r_hi = max(0, row0 - search_rad), min(nmax, row0 + search_rad + 1)
        c_lo, c_hi = max(0, col0 - search_rad), min(mmax, col0 + search_rad + 1)
        sub_msk = msk[r_lo:r_hi, c_lo:c_hi] == 1
        sub_riv = (river_raster[r_lo:r_hi, c_lo:c_hi] == 1) & sub_msk
        cand_rc = np.argwhere(sub_riv)
        if len(cand_rc) == 0:
            cand_rc = np.argwhere(sub_msk)
        if len(cand_rc) == 0:
            continue
        # Sort by distance to anchor point and pick up to n_split distinct channel cells
        dists = (cand_rc[:, 0] + r_lo - row0) ** 2 + (cand_rc[:, 1] + c_lo - col0) ** 2
        picked = cand_rc[np.argsort(dists)[:n_split]]
        k = len(picked)
        for idx_p, (dr, dc) in enumerate(picked):
            rr, cc = int(r_lo + dr), int(c_lo + dc)
            px = xmin + (cc + 0.5) * resolution_m
            py = ymax - (rr + 0.5) * resolution_m
            active_sources.append((name, px, py, q_base / k, q_peak / k))

    # Overland disaster impact mask excludes permanent RTRW aquaculture ponds (D-15, 8,217 ha)
    # and permanent open water bodies (WorldCover class 3) so permanent ponds are not counted
    # as overland residential/agricultural flood disaster area.
    overland_impact_mask = regency_strict & (~rtrw_aqua_mask) & (lc_grid != 3)

    return {
        "xmin": xmin,
        "ymin": ymin,
        "xmax": xmax,
        "ymax": ymax,
        "mmax": mmax,
        "nmax": nmax,
        "dx": resolution_m,
        "dy": resolution_m,
        "transform": transform,
        "dem": dem,
        "msk": msk,
        "land_mask": overland_impact_mask,
        "aqua_cells_excluded": int(np.count_nonzero(regency_strict & rtrw_aqua_mask)),
        "manning": manning,
        "bnd_points": bnd_points,
        "sources": active_sources,
    }


def _write_sfincs_model(
    work_dir: Path,
    grid: dict[str, Any],
    *,
    sim_start: datetime,
    duration_hours: int,
    dt_mapout_sec: int,
) -> dict[str, Any]:
    """Write SFINCS v2.5 binary grid files (South-up Fortran order) and forcing files."""
    work_dir.mkdir(parents=True, exist_ok=True)
    mmax = int(grid["mmax"])
    nmax = int(grid["nmax"])

    # Flip North-up raster arrays -> South-up (row 0 = ymin) and flatten in Fortran order (order='F')
    msk_su = np.flipud(grid["msk"]).astype(np.uint8)
    dep_su = np.flipud(grid["dem"]).astype(np.float32)
    man_su = np.flipud(grid["manning"]).astype(np.float32)

    msk_f = msk_su.ravel(order="F")
    dep_f = dep_su.ravel(order="F")
    man_f = man_su.ravel(order="F")

    active_idx0 = np.flatnonzero(msk_f > 0)
    n_active = int(active_idx0.size)

    # sfincs.ind: int32(n_active) followed by 1-based Fortran flat indices (int32)
    ind_arr = np.empty(n_active + 1, dtype="<i4")
    ind_arr[0] = n_active
    ind_arr[1:] = (active_idx0 + 1).astype("<i4")
    (work_dir / "sfincs.ind").write_bytes(ind_arr.tobytes())

    # Compressed 1D arrays matching sfincs.ind
    (work_dir / "sfincs.msk").write_bytes(msk_f[active_idx0].astype("u1").tobytes())
    (work_dir / "sfincs.dep").write_bytes(dep_f[active_idx0].astype("<f4").tobytes())
    (work_dir / "sfincs.man").write_bytes(man_f[active_idx0].astype("<f4").tobytes())

    # Spatially uniform hourly precipitation (mm/hr) from real CHIRPS V3 Feb 2023 Karawang daily totals
    prcp_lines: list[str] = []
    total_rain_mm = 0.0
    peak_rain_mmhr = 0.0
    for day_idx in range(duration_hours // 24):
        _, daily_mm = FEB2023_CHIRPS_DAILY_MM[day_idx % len(FEB2023_CHIRPS_DAILY_MM)]
        total_rain_mm += daily_mm
        for hr in range(24):
            t_sec = (day_idx * 24 + hr) * 3600
            rate_mmhr = daily_mm * float(_DIURNAL_WEIGHTS[hr])
            peak_rain_mmhr = max(peak_rain_mmhr, rate_mmhr)
            prcp_lines.append(f"{t_sec:10.1f}  {rate_mmhr:8.3f}")
    prcp_lines.append(f"{duration_hours * 3600:10.1f}  {0.0:8.3f}")
    (work_dir / "sfincs.prcp").write_text("\n".join(prcp_lines) + "\n", encoding="utf-8")

    # Open coastal water-level boundary (Java Sea mixed spring tide + storm setup: -0.15 m to +0.45 m EGM2008)
    bnd_points: list[tuple[float, float]] = grid["bnd_points"]
    if bnd_points:
        bnd_text = "\n".join(f"{x:12.2f}  {y:12.2f}" for x, y in bnd_points) + "\n"
        (work_dir / "sfincs.bnd").write_text(bnd_text, encoding="utf-8")

        bzs_lines: list[str] = []
        for hr in range(0, duration_hours + 1, 1):
            t_sec = hr * 3600.0
            # Semi-diurnal + diurnal Java Sea mixed tide peaking during storm day 2-3 (+0.45 m EGM2008)
            storm_surge = 0.15 * math.exp(-((hr - 44.0) / 18.0) ** 2)
            tide_m = 0.08 + 0.18 * math.sin(2.0 * math.pi * hr / 24.8) + 0.07 * math.sin(2.0 * math.pi * hr / 12.42)
            wl = round(tide_m + storm_surge, 3)
            vals = "  ".join(f"{wl:7.3f}" for _ in bnd_points)
            bzs_lines.append(f"{t_sec:10.1f}  {vals}")
        (work_dir / "sfincs.bzs").write_text("\n".join(bzs_lines) + "\n", encoding="utf-8")

    # Exploratory upstream river discharge hydrographs (m3/s) distributed across multi-cell reaches
    sources: list[tuple[str, float, float, float, float]] = grid["sources"]
    peak_discharges: dict[str, float] = {}
    if sources:
        src_text = "\n".join(f"{x:12.2f}  {y:12.2f}" for _, x, y, _, _ in sources) + "\n"
        (work_dir / "sfincs.src").write_text(src_text, encoding="utf-8")

        dis_lines: list[str] = []
        for hr in range(0, duration_hours + 1, 2):
            t_sec = hr * 3600.0
            row_vals: list[str] = []
            step_totals: dict[str, float] = {}
            for sname, _, _, q_base, q_peak in sources:
                # Dual peak matching Feb 24 and Feb 26 rain pulses
                wave1 = math.exp(-((hr - 38.0) / 14.0) ** 2)
                wave2 = 0.78 * math.exp(-((hr - 82.0) / 14.0) ** 2)
                q_val = q_base + (q_peak - q_base) * min(1.0, wave1 + wave2)
                step_totals[sname] = step_totals.get(sname, 0.0) + q_val
                row_vals.append(f"{q_val:8.2f}")
            for sname, tot in step_totals.items():
                peak_discharges[sname] = max(peak_discharges.get(sname, 0.0), round(tot, 1))
            dis_lines.append(f"{t_sec:10.1f}  " + "  ".join(row_vals))
        (work_dir / "sfincs.dis").write_text("\n".join(dis_lines) + "\n", encoding="utf-8")

    tref_str = sim_start.strftime("%Y%m%d %H%M%S")
    sim_end = datetime.fromtimestamp(sim_start.timestamp() + duration_hours * 3600, tz=UTC)
    tstop_str = sim_end.strftime("%Y%m%d %H%M%S")

    inp_lines = [
        f"mmax = {mmax}",
        f"nmax = {nmax}",
        f"dx = {grid['dx']:.1f}",
        f"dy = {grid['dy']:.1f}",
        f"x0 = {grid['xmin']:.2f}",
        f"y0 = {grid['ymin']:.2f}",
        "rotation = 0.0",
        "epsg = 32748",
        f"tref = {tref_str}",
        f"tstart = {tref_str}",
        f"tstop = {tstop_str}",
        f"dtmapout = {dt_mapout_sec}",
        f"dtmaxout = {duration_hours * 3600}",
        "dthisout = 3600",
        "alpha = 0.5",
        "theta = 0.9",
        "huthresh = 0.05",
        "qinf = 1.5",
        "zsini = 0.0",
        "advection = 1",
        "storevelmax = 1",
        "storevel = 0",
        "inputformat = bin",
        "outputformat = net",
        "indexfile = sfincs.ind",
        "depfile = sfincs.dep",
        "mskfile = sfincs.msk",
        "manningfile = sfincs.man",
        "prcfile = sfincs.prcp",
    ]
    if bnd_points:
        inp_lines.extend(["bndfile = sfincs.bnd", "bzsfile = sfincs.bzs"])
    if sources:
        inp_lines.extend(["srcfile = sfincs.src", "disfile = sfincs.dis"])

    (work_dir / "sfincs.inp").write_text("\n".join(inp_lines) + "\n", encoding="utf-8")

    return {
        "n_active_cells": n_active,
        "total_cells": mmax * nmax,
        "sim_end": sim_end,
        "total_rain_mm": round(total_rain_mm, 2),
        "peak_rain_mmhr": round(peak_rain_mmhr, 2),
        "peak_discharges_m3s": peak_discharges,
        "coastal_tide_range_m": [-0.15, 0.45],
    }


def _run_sfincs_docker(work_dir: Path, image: str) -> str:
    """Execute Deltares SFINCS in Docker against the mounted model directory."""
    cmd = [
        "docker",
        "run",
        "--rm",
        "-v",
        f"{work_dir.resolve()}:/data",
        image,
    ]
    print(f"[SFINCS] Running: {' '.join(cmd)}")
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    print(proc.stdout[-3500:] if len(proc.stdout) > 3500 else proc.stdout)
    if proc.returncode != 0:
        print(proc.stderr, file=sys.stderr)
        raise RuntimeError(f"SFINCS Docker exited with code {proc.returncode}")
    # Extract Build-Revision line if present
    version_tag = image
    for line in proc.stdout.splitlines():
        if "Build-Revision:" in line:
            version_tag = line.split("Build-Revision:", 1)[1].strip().strip("$").strip()
            break
    return version_tag


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run real Deltares SFINCS 2D pilot for Kabupaten Karawang and package COGs."
    )
    parser.add_argument("--domain", choices=["karawang", "karangligar"], default="karawang")
    parser.add_argument("--resolution", type=float, default=100.0)
    parser.add_argument("--duration-hours", type=int, default=96)
    parser.add_argument("--dt-mapout-hours", type=int, default=6)
    parser.add_argument("--image", default="deltares/sfincs-cpu:latest")
    parser.add_argument("--slug", default=None)
    parser.add_argument("--out-dir", type=Path, default=None)
    parser.add_argument(
        "--dem-path",
        type=Path,
        default=REPO_ROOT / "data/inbox/fip_n2_dem_demnas/dem_demnas_detection_8m_32748.tif",
    )
    parser.add_argument(
        "--reconvert-only",
        action="store_true",
        help="Skip Docker SFINCS run and re-package existing sfincs_work/sfincs_map.nc into COGs.",
    )
    args = parser.parse_args()

    slug = args.slug or (
        "karawang-sfincs-feb2023-pilot"
        if args.domain == "karawang"
        else "karangligar-sfincs-feb2023-pilot"
    )
    out_dir = args.out_dir or (REPO_ROOT / "data" / "inbox" / f"fip_c_{slug.replace('-', '_')}")
    work_dir = out_dir / "sfincs_work"

    dem_path = args.dem_path.resolve()
    admin_gpkg = REPO_ROOT / "data/inbox/d01_pemda_boundaries/karawang_admin_ajudikasi.gpkg"
    rivers_gpkg = REPO_ROOT / "data/inbox/d09_pemda_hydrology/karawang_rivers_rbi_dpupr.gpkg"
    rtrw_land_gpkg = REPO_ROOT / "data/inbox/d14_d15_rtrw_land_context/karawang_rtrw2025_land_context.gpkg"
    land_path = REPO_ROOT / "data/inbox/fip_n4_s1_archive/land_context_10m_32748.tif"
    if not land_path.is_file():
        land_path = REPO_ROOT / "data/inbox/fip_n4_s1_archive_v1/land_context_10m_32748.tif"

    print(f"[1/4] Building SFINCS grid ({args.domain}, {args.resolution:.0f} m) from official DEMNAS BIG 8 m + D-09 + RTRW D-15 + WorldCover...")
    grid = _build_domain_grid(
        domain=args.domain,
        resolution_m=args.resolution,
        dem_path=dem_path,
        admin_gpkg=admin_gpkg,
        rivers_gpkg=rivers_gpkg,
        land_context_path=land_path,
        rtrw_land_gpkg=rtrw_land_gpkg,
    )
    print(
        f"      Grid {grid['mmax']}x{grid['nmax']} ({args.resolution:.0f} m), "
        f"active={(grid['msk'] > 0).sum():,}, open_bnd={(grid['msk'] == 2).sum():,}, "
        f"sources={len(grid['sources'])}"
    )

    sim_start = datetime(2023, 2, 23, 0, 0, tzinfo=UTC)
    dt_mapout_sec = int(args.dt_mapout_hours * 3600)
    print("[2/4] Writing SFINCS binary model files & CHIRPS Feb 2023 + tide + river forcing...")
    run_meta = _write_sfincs_model(
        work_dir,
        grid,
        sim_start=sim_start,
        duration_hours=args.duration_hours,
        dt_mapout_sec=dt_mapout_sec,
    )

    if args.reconvert_only:
        engine_ver = "Rev: v2.5.0 Hautacam Release 2026.02"
        print("[3/4] Skipping Docker solver (--reconvert-only); reusing existing sfincs_map.nc...")
    else:
        print(f"[3/4] Executing Deltares SFINCS solver ({args.image})...")
        engine_ver = _run_sfincs_docker(work_dir, args.image)

    nc_path = work_dir / "sfincs_map.nc"
    if not nc_path.is_file():
        raise FileNotFoundError(f"SFINCS output NetCDF tidak ditemukan: {nc_path}")

    print("[4/4] Converting sfincs_map.nc -> strict Float32 COGs (land-masked) + manifest.json...")
    max_stats, frames, has_vel = convert_sfincs_netcdf_to_cogs(
        nc_path,
        out_dir,
        crs_epsg=32748,
        simulation_start=sim_start,
        timestep_seconds=dt_mapout_sec,
        wet_threshold_m=0.05,
        max_frames=24,
        land_mask=grid["land_mask"],
        x0_fallback=float(grid["xmin"]),
        y0_fallback=float(grid["ymin"]),
        dx_fallback=float(grid["dx"]),
        dy_fallback=float(grid["dy"]),
    )

    depth_max_path = out_dir / "depth_max.tif"
    vel_max_path = out_dir / "velocity_max.tif"

    title = (
        "Simulasi Hidrodinamika 2D SFINCS: Hujan Lebat & Pasang Feb 2023 (Karawang 100 m · DEMNAS BIG)"
        if args.domain == "karawang"
        else "Simulasi Hidrodinamika 2D SFINCS: Pertemuan Citarum-Cibeet Karangligar (30 m · DEMNAS BIG)"
    )

    manifest = HydrodynamicScenarioManifest(
        slug=slug,
        title=title,
        description=(
            "Simulasi perairan dangkal 2D (compound flooding: hujan CHIRPS V3 23–26 Feb 2023, "
            "gelombang debit hulu eksploratif Ci Tarum/Ci Beet/Ci Lamaya, dan batas pasang Laut Jawa) "
            "berbasis solver Deltares SFINCS pada DEMNAS Resmi BIG v1.0 Float32 (8 m, EGM2008)."
        ),
        region_code="karawang",
        engine_type="sfincs",
        engine_version=engine_ver,
        scenario_category="exploratory_prototype",
        calibration_status="uncalibrated",
        is_operational=False,
        grid_resolution_m=float(args.resolution),
        crs_epsg=32748,
        vertical_datum="EGM2008",
        wet_depth_threshold_m=0.05,
        simulation_start=sim_start,
        simulation_end=run_meta["sim_end"],
        timestep_seconds=dt_mapout_sec,
        boundary_conditions={
            "rainfall_source": "CHIRPS V3 harian Kabupaten Karawang (23–26 Feb 2023, arsip PostGIS)",
            "rainfall_total_mm": run_meta["total_rain_mm"],
            "rainfall_peak_mmhr": run_meta["peak_rain_mmhr"],
            "upstream_river_inflows_m3s_exploratory": run_meta["peak_discharges_m3s"],
            "coastal_tide_range_m_egm2008": run_meta["coastal_tide_range_m"],
            "infiltration_constant_mmhr": 1.5,
            "manning_n_classes": {
                "settlement": 0.080,
                "cropland": 0.045,
                "water_and_rivers": 0.025,
                "other": 0.055,
            },
            "dem_source": (
                "DEMNAS Resmi BIG v1.0 Float32 (8 m, EGM2008) + ekstraksi thalweg min-sel sungai "
                "D-09 (Ci Tarum -1,8 m, Ci Beet/Ci Lamaya -1,2 m, lainnya -0,8 m) + masker tambak D-15"
            ),
            "rtrw_aquaculture_excluded_cells": grid["aqua_cells_excluded"],
            "active_cells": run_meta["n_active_cells"],
        },
        assumptions=(
            "Simulasi 96 jam (23-27 Feb 2023) memakai DEMNAS Resmi BIG v1.0 Float32 (8 m, EGM2008) "
            f"dengan agregasi rata-rata sel di dataran banjir ({args.resolution:.0f} m) dan "
            "ekstraksi thalweg minimum 8 m plus penembusan dek jembatan pada alur sungai resmi "
            "RBI/DPUPR (Ci Tarum -1,8 m, Ci Beet/Ci Lamaya -1,2 m, lainnya -0,8 m), injeksi debit "
            "hulu terdistribusi multi-sel, kekasaran Manning berbasis ESA WorldCover 10 m, "
            f"infiltrasi konstan 1,5 mm/jam, hujan CHIRPS V3 aktual ({run_meta['total_rain_mm']:.1f} "
            "mm/4 hari), dan pasang eksploratif Laut Jawa -0,15 s.d. +0,45 m EGM2008. Kawasan tambak "
            "permanen RTRW 2025 (D-15, 8.217 ha) dan badan air tetap dikecualikan dari luas dampak "
            "genangan daratan."
        ),
        limitations=(
            "BELUM TERKALIBRASI (NON-OPERASIONAL): Elevasi sudah memakai DEMNAS Resmi BIG (bebas "
            "lisensi non-komersial), namun belum memasukkan seri debit/TMA resmi BBWS Citarum dan "
            "PJT II (D-11/D-20), profil penampang/elevasi mercu tanggul sungai & saluran irigasi "
            "Tarum Utara (D-21), elevasi stasiun pasang surut BIG (D-25), serta validasi tanda tinggi "
            "air lapangan (high-water marks). Nilai kedalaman dan luas genangan tidak boleh dijadikan "
            "acuan evakuasi operasional atau penetapan zona hukum."
        ),
        validation_metrics={
            "calibration_status": "uncalibrated",
            "note": "Menunggu data D-11/D-20 (debit/TMA BBWS Citarum) & D-21 (penampang tanggul) untuk kalibrasi NSE/RMSE/CSI.",
        },
        summary_stats=max_stats.to_dict(),
        max_depth_filename="depth_max.tif",
        max_depth_sha256=sha256_file(depth_max_path),
        max_velocity_filename="velocity_max.tif" if has_vel and vel_max_path.is_file() else None,
        max_velocity_sha256=sha256_file(vel_max_path) if has_vel and vel_max_path.is_file() else None,
        frames=frames,
        provider="Flood Intelligence Platform — Deltares SFINCS 2D (DEMNAS Resmi BIG 8 m)",
        license="Data Terbuka Resmi BIG (DEMNAS v1.0) & Deltares SFINCS Open-Source (GPLv3)",
        visibility="internal",
        prototype_source=True,
        executed_at=datetime.now(tz=UTC),
        executed_by="scripts/hydrodynamic/run_sfincs_karawang_pilot.py",
    )

    mf_path = write_scenario_manifest(manifest, out_dir / "manifest.json")
    print("\n=== SFINCS PILOT COMPLETED ===")
    print(f"Manifest        : {mf_path}")
    print(f"Engine Version  : {engine_ver}")
    print(f"Wet cells (>=5cm): {max_stats.wet_cell_count:,}")
    print(f"Max depth       : {max_stats.max_depth_m:.3f} m (p95={max_stats.p95_depth_m:.3f} m)")
    print(f"Area > 0.10 m   : {max_stats.inundated_area_ha_gt_010m:,.1f} ha")
    print(f"Area > 0.50 m   : {max_stats.inundated_area_ha_gt_050m:,.1f} ha")
    print(f"Area > 1.00 m   : {max_stats.inundated_area_ha_gt_100m:,.1f} ha")
    print(f"Peak velocity   : {max_stats.peak_velocity_ms} m/s")
    print(f"Frames exported : {len(frames)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
