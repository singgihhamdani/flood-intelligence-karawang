"""Engine-agnostic 2D hydrodynamic raster converter (SFINCS NetCDF4 & HEC-RAS 2D GeoTIFF -> COG).

Converts raw hydrodynamic outputs into strict `rio-cogeo`-validated Float32 Cloud-Optimized
GeoTIFFs in metric UTM CRS (EPSG:32748) with wet-cell masking (`h < 0.05 m` -> `-9999.0`),
ready for allowlisted TiTiler rendering and exact pixel depth/velocity queries.
"""

from __future__ import annotations

import hashlib
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from numpy.typing import NDArray
from rasterio.crs import CRS
from rasterio.transform import Affine, from_origin
from rasterio.warp import Resampling, calculate_default_transform, reproject
from rio_cogeo.cogeo import cog_translate, cog_validate
from rio_cogeo.profiles import cog_profiles

from app.geoprocessing.hydrodynamic.contract import ScenarioFrameArtifact

NODATA_F32 = np.float32(-9999.0)


def validate_cog(path: Path) -> tuple[bool, list[str]]:
    """Validate a Cloud-Optimized GeoTIFF file using rio-cogeo."""
    ok, errors, _warnings = cog_validate(str(path), quiet=True)
    return bool(ok), [str(e) for e in (errors or [])]


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest of a file in streaming 1 MB chunks."""
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


@dataclass(frozen=True)
class DepthSummaryStats:
    """Standardized physical summary metrics computed from a Float32 flood depth raster."""

    wet_cell_count: int
    max_depth_m: float
    p95_depth_m: float
    mean_wet_depth_m: float
    inundated_area_ha_gt_005m: float
    inundated_area_ha_gt_010m: float
    inundated_area_ha_gt_050m: float
    inundated_area_ha_gt_100m: float
    peak_velocity_ms: float | None = None

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "wet_cell_count": self.wet_cell_count,
            "max_depth_m": self.max_depth_m,
            "p95_depth_m": self.p95_depth_m,
            "mean_wet_depth_m": self.mean_wet_depth_m,
            "inundated_area_ha_gt_005m": self.inundated_area_ha_gt_005m,
            "inundated_area_ha_gt_010m": self.inundated_area_ha_gt_010m,
            "inundated_area_ha_gt_050m": self.inundated_area_ha_gt_050m,
            "inundated_area_ha_gt_100m": self.inundated_area_ha_gt_100m,
        }
        if self.peak_velocity_ms is not None:
            out["peak_velocity_ms"] = self.peak_velocity_ms
        return out


def compute_depth_stats(
    depth_arr: NDArray[np.float32],
    pixel_area_m2: float,
    *,
    wet_threshold_m: float = 0.05,
    nodata: float = -9999.0,
    velocity_arr: NDArray[np.float32] | None = None,
) -> DepthSummaryStats:
    """Compute physical inundated area & depth distribution metrics on wet cells."""
    valid = np.isfinite(depth_arr) & (depth_arr != np.float32(nodata)) & (depth_arr >= 0.0)
    wet = valid & (depth_arr >= np.float32(wet_threshold_m))
    wet_count = int(np.count_nonzero(wet))

    peak_vel: float | None = None
    if velocity_arr is not None:
        v_ok = (
            np.isfinite(velocity_arr)
            & (velocity_arr != np.float32(nodata))
            & (velocity_arr >= 0)
        )
        if np.any(v_ok):
            peak_vel = round(float(np.max(velocity_arr[v_ok])), 3)

    if wet_count == 0:
        return DepthSummaryStats(
            wet_cell_count=0,
            max_depth_m=0.0,
            p95_depth_m=0.0,
            mean_wet_depth_m=0.0,
            inundated_area_ha_gt_005m=0.0,
            inundated_area_ha_gt_010m=0.0,
            inundated_area_ha_gt_050m=0.0,
            inundated_area_ha_gt_100m=0.0,
            peak_velocity_ms=peak_vel,
        )

    vals = depth_arr[wet]
    cell_ha = pixel_area_m2 / 10_000.0
    return DepthSummaryStats(
        wet_cell_count=wet_count,
        max_depth_m=round(float(np.max(vals)), 3),
        p95_depth_m=round(float(np.percentile(vals, 95)), 3),
        mean_wet_depth_m=round(float(np.mean(vals)), 3),
        inundated_area_ha_gt_005m=round(wet_count * cell_ha, 2),
        inundated_area_ha_gt_010m=round(int(np.count_nonzero(vals >= 0.10)) * cell_ha, 2),
        inundated_area_ha_gt_050m=round(int(np.count_nonzero(vals >= 0.50)) * cell_ha, 2),
        inundated_area_ha_gt_100m=round(int(np.count_nonzero(vals >= 1.00)) * cell_ha, 2),
        peak_velocity_ms=peak_vel,
    )


def write_float32_cog(
    arr: NDArray[np.float32],
    transform: Affine,
    crs: Any,
    out_path: Path,
    *,
    nodata: float = -9999.0,
) -> Path:
    """Write a strict `rio-cogeo`-valid Float32 Cloud-Optimized GeoTIFF."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    clean = np.where(np.isfinite(arr), arr, np.float32(nodata)).astype(np.float32, copy=False)

    with tempfile.NamedTemporaryFile(suffix=".tif", delete=False) as tf:
        tmp_path = Path(tf.name)
    try:
        with rasterio.open(
            tmp_path,
            "w",
            driver="GTiff",
            height=clean.shape[0],
            width=clean.shape[1],
            count=1,
            dtype="float32",
            crs=crs,
            transform=transform,
            nodata=nodata,
            compress="deflate",
            predictor=3,
        ) as dst:
            dst.write(clean, 1)

        profile: dict[str, Any] = dict(
            cog_profiles.get("deflate")  # type: ignore[no-untyped-call]
        )
        profile.update({"predictor": 3, "blockxsize": 256, "blockysize": 256})
        min_dim = min(clean.shape[0], clean.shape[1])
        overview_level = 0
        dim = min_dim
        while dim >= 128 and overview_level < 5:
            overview_level += 1
            dim //= 2
        cog_translate(
            str(tmp_path),
            str(out_path),
            profile,
            overview_level=overview_level,
            overview_resampling="average",
            quiet=True,
        )
        is_valid, errors, _warnings = cog_validate(str(out_path), quiet=True)
        if not is_valid:
            raise ValueError(f"COG {out_path.name} gagal validasi rio-cogeo: {errors}")
        return out_path
    finally:
        tmp_path.unlink(missing_ok=True)


def convert_geotiff_to_scenario_cog(
    src_tif: Path,
    out_cog: Path,
    *,
    target_epsg: int = 32748,
    wet_threshold_m: float | None = 0.05,
    max_physical_value: float = 50.0,
) -> tuple[DepthSummaryStats | None, float]:
    """Normalize any engine GeoTIFF (e.g. HEC-RAS 2D RAS Mapper) to strict Float32 UTM COG.

    Returns `(depth_stats_if_depth, pixel_resolution_m)`.
    """
    dst_crs = CRS.from_epsg(target_epsg)
    with rasterio.open(src_tif) as src:
        if src.crs is None:
            raise ValueError(f"Raster sumber {src_tif.name} tidak memiliki definisi CRS.")
        src_arr = src.read(1).astype(np.float32, copy=False)
        src_nodata = src.nodata
        if src_nodata is not None and np.isfinite(src_nodata):
            src_arr = np.where(src_arr == np.float32(src_nodata), np.nan, src_arr)

        if src.crs == dst_crs:
            dst_arr = src_arr.copy()
            dst_transform = src.transform
        else:
            dst_transform, dst_w, dst_h = calculate_default_transform(
                src.crs, dst_crs, src.width, src.height, *src.bounds
            )
            dst_arr = np.full((dst_h, dst_w), np.nan, dtype=np.float32)
            reproject(
                source=src_arr,
                destination=dst_arr,
                src_transform=src.transform,
                src_crs=src.crs,
                src_nodata=np.nan,
                dst_transform=dst_transform,
                dst_crs=dst_crs,
                dst_nodata=np.nan,
                resampling=Resampling.bilinear,
            )

    # Mask negative, non-finite, or unphysical values to NODATA_F32
    valid = np.isfinite(dst_arr) & (dst_arr >= 0.0) & (dst_arr <= np.float32(max_physical_value))
    if wet_threshold_m is not None:
        valid &= dst_arr >= np.float32(wet_threshold_m)
    masked = np.where(valid, dst_arr, NODATA_F32).astype(np.float32)

    write_float32_cog(masked, dst_transform, dst_crs, out_cog, nodata=float(NODATA_F32))
    px_res = abs(float(dst_transform.a))
    px_area = abs(float(dst_transform.a * dst_transform.e))
    stats = (
        compute_depth_stats(
            masked,
            px_area,
            wet_threshold_m=wet_threshold_m if wet_threshold_m is not None else 0.05,
        )
        if wet_threshold_m is not None
        else None
    )
    return stats, round(px_res, 2)


def _read_netcdf_var(nc_path: Path, var_name: str) -> tuple[NDArray[np.float32], dict[str, Any]]:
    uri = f'NETCDF:"{nc_path}":{var_name}'
    with rasterio.open(uri) as src:
        arr = src.read().astype(np.float32, copy=False)
        meta: dict[str, Any] = {
            "transform": src.transform,
            "crs": src.crs,
            "nodata": src.nodata,
            "tags": src.tags(),
            "band_tags": [src.tags(i) for i in range(1, src.count + 1)],
        }
    return arr, meta


def _resolve_sfincs_grid_transform(
    nc_path: Path,
    zb_shape: tuple[int, int],
    x0_fallback: float | None = None,
    y0_fallback: float | None = None,
    dx_fallback: float | None = None,
    dy_fallback: float | None = None,
) -> tuple[Affine, bool]:
    """Derive exact north-up Affine transform and whether rows must be flipped vertically.

    SFINCS writes `sfincs_map.nc` on a regular grid with `x` (2D or 1D) and `y` (2D or 1D)
    cell-center coordinates in meters (typically south-to-north).
    """
    nrows, ncols = zb_shape
    try:
        x_arr, _ = _read_netcdf_var(nc_path, "x")
        y_arr, _ = _read_netcdf_var(nc_path, "y")
        x2d = x_arr[0] if x_arr.ndim == 3 else x_arr
        y2d = y_arr[0] if y_arr.ndim == 3 else y_arr
        if x2d.shape == zb_shape and y2d.shape == zb_shape:
            dx = float(abs(x2d[0, 1] - x2d[0, 0])) if ncols > 1 else float(dx_fallback or 100.0)
            dy = float(abs(y2d[1, 0] - y2d[0, 0])) if nrows > 1 else float(dy_fallback or dx)
            # Check if row 0 is south (y increases with row index) -> flip needed for north-up COG
            flip_ud = bool(nrows > 1 and y2d[1, 0] > y2d[0, 0])
            west = float(np.min(x2d)) - dx / 2.0
            north = float(np.max(y2d)) + dy / 2.0
            return from_origin(west, north, dx, dy), flip_ud
    except Exception:
        pass

    if x0_fallback is None or y0_fallback is None or dx_fallback is None:
        raise ValueError(
            "Tidak dapat menentukan geotransform dari sfincs_map.nc; "
            "berikan x0_fallback, y0_fallback, dx_fallback."
        )
    dy = dy_fallback or dx_fallback
    north = y0_fallback + nrows * dy
    return from_origin(x0_fallback, north, dx_fallback, dy), True


def convert_sfincs_netcdf_to_cogs(
    nc_path: Path,
    out_dir: Path,
    *,
    crs_epsg: int = 32748,
    simulation_start: datetime,
    timestep_seconds: int = 3600,
    wet_threshold_m: float = 0.05,
    max_frames: int = 48,
    land_mask: NDArray[np.bool_] | None = None,
    x0_fallback: float | None = None,
    y0_fallback: float | None = None,
    dx_fallback: float | None = None,
    dy_fallback: float | None = None,
) -> tuple[DepthSummaryStats, list[ScenarioFrameArtifact], bool]:
    """Unpack Deltares SFINCS `sfincs_map.nc` into strict Float32 COGs + frame metadata.

    Writes:
      - `out_dir/depth_max.tif`
      - `out_dir/velocity_max.tif` (when `umax` is present in NetCDF)
      - `out_dir/frames/depth_t000.tif` ... `depth_tNNN.tif` (from `zs - zb`)

    Returns `(max_stats, frame_artifacts, has_velocity_max)`.
    """
    if not nc_path.is_file():
        raise FileNotFoundError(f"Berkas output SFINCS NetCDF tidak ditemukan: {nc_path}")

    out_dir.mkdir(parents=True, exist_ok=True)
    frames_dir = out_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    crs = CRS.from_epsg(crs_epsg)

    zb_raw, zb_meta = _read_netcdf_var(nc_path, "zb")
    zb = zb_raw[0] if zb_raw.ndim == 3 else zb_raw
    zb_nd = zb_meta["nodata"]
    if zb_nd is not None and np.isfinite(zb_nd):
        zb = np.where(zb == np.float32(zb_nd), np.nan, zb)
    # SFINCS writes -99999.0 or large FillValue for inactive cells outside active mask
    zb = np.where((np.abs(zb) > np.float32(1e4)) | (zb < np.float32(-500.0)), np.nan, zb)

    transform, flip_ud = _resolve_sfincs_grid_transform(
        nc_path,
        (zb.shape[0], zb.shape[1]),
        x0_fallback=x0_fallback,
        y0_fallback=y0_fallback,
        dx_fallback=dx_fallback,
        dy_fallback=dy_fallback,
    )
    if flip_ud:
        zb = np.flipud(zb)

    def _clean_var(arr2d: NDArray[np.float32], nd: Any) -> NDArray[np.float32]:
        res = np.flipud(arr2d) if flip_ud else arr2d.copy()
        if nd is not None and np.isfinite(nd):
            res = np.where(res == np.float32(nd), np.nan, res)
        # SFINCS default NetCDF FillValue is ~9.96921e36 or -99999.0
        res = np.where((np.abs(res) > np.float32(1e4)) | (res < np.float32(-500.0)), np.nan, res)
        return res

    domain_ok = np.ones(zb.shape, dtype=bool)
    if land_mask is not None and land_mask.shape == zb.shape:
        domain_ok &= land_mask

    # Extract per-timestep water levels `zs(time, y, x)` -> depth `h(t) = max(0, zs(t) - zb)`
    zs_stack, zs_meta = _read_netcdf_var(nc_path, "zs")
    n_steps = zs_stack.shape[0] if zs_stack.ndim == 3 else 1
    stride = max(1, (n_steps + max_frames - 1) // max_frames) if max_frames > 0 else 1

    px_area = abs(float(transform.a * transform.e))
    running_max_depth = np.full(zb.shape, np.nan, dtype=np.float32)
    frames: list[ScenarioFrameArtifact] = []

    for frame_idx, step_i in enumerate(range(0, n_steps, stride)):
        raw_slice = zs_stack[step_i] if zs_stack.ndim == 3 else zs_stack
        zs_t = _clean_var(raw_slice, zs_meta["nodata"])
        depth_t = zs_t - zb
        ok_t = (
            domain_ok
            & np.isfinite(depth_t)
            & (depth_t >= np.float32(wet_threshold_m))
            & (depth_t < 50.0)
        )
        masked_t = np.where(ok_t, depth_t, NODATA_F32).astype(np.float32)
        running_max_depth = np.where(
            ok_t & ((~np.isfinite(running_max_depth)) | (depth_t > running_max_depth)),
            depth_t,
            running_max_depth,
        )

        rel_name = f"frames/depth_t{frame_idx:03d}.tif"
        cog_path = out_dir / rel_name
        write_float32_cog(masked_t, transform, crs, cog_path, nodata=float(NODATA_F32))
        f_stats = compute_depth_stats(masked_t, px_area, wet_threshold_m=wet_threshold_m)
        offset_sec = step_i * timestep_seconds
        step_dt = simulation_start.astimezone(UTC) + timedelta(seconds=offset_sec)
        frames.append(
            ScenarioFrameArtifact(
                frame_index=frame_idx,
                step_time=step_dt,
                offset_hours=round(offset_sec / 3600.0, 2),
                depth_filename=rel_name,
                depth_sha256=sha256_file(cog_path),
                inundated_area_ha=f_stats.inundated_area_ha_gt_005m,
                max_depth_m=f_stats.max_depth_m,
            )
        )

    # Prefer SFINCS exact `zsmax` (max over ALL internal sub-timesteps) if available
    try:
        zsmax_raw, zsmax_meta = _read_netcdf_var(nc_path, "zsmax")
        zsmax_2d = zsmax_raw[-1] if zsmax_raw.ndim == 3 else zsmax_raw
        zsmax = _clean_var(zsmax_2d, zsmax_meta["nodata"])
        depth_max = zsmax - zb
    except Exception:
        depth_max = running_max_depth

    ok_max = (
        domain_ok
        & np.isfinite(depth_max)
        & (depth_max >= np.float32(wet_threshold_m))
        & (depth_max < 50.0)
    )
    depth_max_masked = np.where(ok_max, depth_max, NODATA_F32).astype(np.float32)
    write_float32_cog(
        depth_max_masked, transform, crs, out_dir / "depth_max.tif", nodata=float(NODATA_F32)
    )

    vel_max_masked: NDArray[np.float32] | None = None
    has_velocity = False
    for vel_var in ("vmax", "umax"):
        try:
            umax_raw, umax_meta = _read_netcdf_var(nc_path, vel_var)
            umax_2d = umax_raw[-1] if umax_raw.ndim == 3 else umax_raw
            umax = _clean_var(umax_2d, umax_meta["nodata"])
            ok_v = ok_max & np.isfinite(umax) & (umax >= np.float32(0.01)) & (umax < 30.0)
            vel_max_masked = np.where(ok_v, umax, NODATA_F32).astype(np.float32)
            write_float32_cog(
                vel_max_masked,
                transform,
                crs,
                out_dir / "velocity_max.tif",
                nodata=float(NODATA_F32),
            )
            has_velocity = True
            break
        except Exception:
            continue

    max_stats = compute_depth_stats(
        depth_max_masked,
        px_area,
        wet_threshold_m=wet_threshold_m,
        velocity_arr=vel_max_masked,
    )
    return max_stats, frames, has_velocity
