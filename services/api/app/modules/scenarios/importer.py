"""Engine-agnostic 2D hydrodynamic scenario importer (PRD v1.1 FR-17 Tier C)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import UUID

import numpy as np
import rasterio
from pyproj import Transformer
from rasterio.features import rasterize
from rasterio.warp import transform_bounds
from shapely import wkb
from shapely.ops import transform as shapely_transform
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.database import utc_now
from app.geoprocessing.hydrodynamic.contract import (
    HydrodynamicScenarioManifest,
    load_scenario_manifest,
)
from app.geoprocessing.hydrodynamic.converter import (
    NODATA_F32,
    compute_depth_stats,
    sha256_file,
    validate_cog,
)
from app.geoprocessing.vector.ingest import ImportValidationError
from app.modules.audit.service import record_audit_log
from app.modules.catalog.importer import (
    _bbox_wkt,
    _ensure_methodology,
    _get_region,
    _register_versioned_asset,
    _upsert_dataset,
)
from app.modules.catalog.models import AnalysisRun, DataAsset
from app.modules.jobs.service import complete_job, fail_job, log_job_step, start_job
from app.modules.scenarios.models import FloodScenario, FloodScenarioFrame
from app.storage.base import StorageBackend


@dataclass(frozen=True)
class ScenarioImportResult:
    job_id: UUID
    analysis_run_id: UUID
    dataset_id: UUID
    scenario_id: UUID
    scenario_slug: str
    engine_type: str
    calibration_status: str
    is_operational: bool
    frames_loaded: int
    affected_villages_count: int
    max_depth_m: float
    inundated_area_ha_gt_010m: float


def _verify_cog_file(path: Path, expected_sha256: str, label: str) -> dict[str, Any]:
    """Verify file existence, SHA-256 digest, Float32 COG validity, and raster metadata."""
    if not path.is_file():
        raise ImportValidationError(
            "missing-artifact", f"File COG '{label}' tidak ditemukan: {path}"
        )
    actual_sha = sha256_file(path)
    if actual_sha.lower() != expected_sha256.lower():
        raise ImportValidationError(
            "checksum-mismatch",
            f"SHA-256 tidak cocok untuk '{label}': diharapkan {expected_sha256[:12]}..., "
            f"aktual {actual_sha[:12]}...",
        )
    valid, errors = validate_cog(path)
    if not valid:
        raise ImportValidationError(
            "invalid-cog",
            f"Raster '{label}' gagal validasi Cloud-Optimized GeoTIFF: {'; '.join(errors)}",
        )
    with rasterio.open(path) as src:
        epsg = src.crs.to_epsg() if src.crs else None
        bbox_wgs84 = tuple(
            float(v) for v in transform_bounds(src.crs, "EPSG:4326", *src.bounds, densify_pts=21)
        )
        px_x = abs(float(src.transform.a))
        px_y = abs(float(src.transform.e))
        return {
            "width": int(src.width),
            "height": int(src.height),
            "dtype": str(src.dtypes[0]),
            "crs_epsg": epsg,
            "crs_wkt": src.crs.to_string() if src.crs else None,
            "nodata": float(src.nodata) if src.nodata is not None else float(NODATA_F32),
            "pixel_size_m": round(math.sqrt(px_x * px_y), 3),
            "pixel_area_m2": px_x * px_y,
            "bbox_wgs84": bbox_wgs84,
            "size_bytes": path.stat().st_size,
        }


def _compute_village_impacts(
    db: Session,
    *,
    region_id: UUID,
    depth_cog_path: Path,
    velocity_cog_path: Path | None,
    wet_threshold_m: float,
    limit: int = 80,
) -> list[dict[str, Any]]:
    """Compute per-village simulated inundation statistics directly from the Float32 COG."""
    rows = db.execute(
        text(
            """
            SELECT
                v.id::text AS area_id,
                v.code AS village_code,
                v.name AS village_name,
                d.name AS district_name,
                ST_AsBinary(v.geom) AS geom_wkb
            FROM public.administrative_areas v
            LEFT JOIN public.administrative_areas d ON d.id = v.parent_id
            WHERE v.region_id = :region_id
              AND v.level = 'village'
              AND v.is_current = true
            ORDER BY v.code ASC
            """
        ),
        {"region_id": str(region_id)},
    ).all()
    if not rows:
        return []

    with rasterio.open(depth_cog_path) as d_src:
        depth_arr = d_src.read(1).astype(np.float32, copy=False)
        nodata = float(d_src.nodata) if d_src.nodata is not None else float(NODATA_F32)
        transform = d_src.transform
        out_shape = (d_src.height, d_src.width)
        crs_epsg = d_src.crs.to_epsg() if d_src.crs else 32748
        px_ha = abs(float(transform.a * transform.e)) / 10_000.0

    vel_arr: np.ndarray | None = None
    if velocity_cog_path is not None and velocity_cog_path.is_file():
        with rasterio.open(velocity_cog_path) as v_src:
            if (v_src.height, v_src.width) == out_shape:
                vel_arr = v_src.read(1).astype(np.float32, copy=False)

    transformer = Transformer.from_crs("EPSG:4326", f"EPSG:{crs_epsg}", always_xy=True)

    shapes: list[tuple[Any, int]] = []
    meta_by_idx: dict[int, tuple[str, str, str, str | None]] = {}
    for idx, row in enumerate(rows, start=1):
        raw_wkb = bytes(row.geom_wkb)
        geom_wgs84 = wkb.loads(raw_wkb)
        geom_proj = shapely_transform(transformer.transform, geom_wgs84)
        shapes.append((geom_proj.__geo_interface__, idx))
        meta_by_idx[idx] = (
            str(row.area_id),
            str(row.village_code),
            str(row.village_name),
            str(row.district_name) if row.district_name else None,
        )

    zone_ids = rasterize(
        shapes,
        out_shape=out_shape,
        transform=transform,
        fill=0,
        dtype="int32",
        all_touched=False,
    )

    wet_mask = (
        (zone_ids > 0)
        & np.isfinite(depth_arr)
        & (depth_arr != np.float32(nodata))
        & (depth_arr >= np.float32(wet_threshold_m))
    )
    if not np.any(wet_mask):
        return []

    wet_rows, wet_cols = np.where(wet_mask)
    z_wet = zone_ids[wet_rows, wet_cols]
    d_wet = depth_arr[wet_rows, wet_cols]
    v_wet: np.ndarray | None = vel_arr[wet_rows, wet_cols] if vel_arr is not None else None
    inv_transformer = Transformer.from_crs(f"EPSG:{crs_epsg}", "EPSG:4326", always_xy=True)

    unique_zones = np.unique(z_wet)
    impacts: list[dict[str, Any]] = []
    for zid in unique_zones:
        sel = z_wet == zid
        vals = d_wet[sel]
        cnt_005 = int(vals.size)
        if cnt_005 == 0:
            continue
        cnt_010 = int(np.count_nonzero(vals >= np.float32(0.10)))
        cnt_050 = int(np.count_nonzero(vals >= np.float32(0.50)))
        cnt_100 = int(np.count_nonzero(vals >= np.float32(1.00)))

        peak_local_idx = int(np.argmax(vals))
        pr = int(wet_rows[sel][peak_local_idx])
        pc = int(wet_cols[sel][peak_local_idx])
        px_x, px_y = transform * (pc + 0.5, pr + 0.5)
        peak_lon, peak_lat = inv_transformer.transform(px_x, px_y)

        peak_vel: float | None = None
        if v_wet is not None:
            vv = v_wet[sel]
            v_ok = np.isfinite(vv) & (vv != np.float32(nodata)) & (vv >= np.float32(0.0))
            if np.any(v_ok):
                peak_vel = round(float(np.max(vv[v_ok])), 3)

        area_id, vcode, vname, dname = meta_by_idx[int(zid)]
        impacts.append(
            {
                "area_id": area_id,
                "village_code": vcode,
                "village_name": vname,
                "district_name": dname,
                "inundated_area_ha_gt_005m": round(cnt_005 * px_ha, 2),
                "inundated_area_ha_gt_010m": round(cnt_010 * px_ha, 2),
                "inundated_area_ha_gt_050m": round(cnt_050 * px_ha, 2),
                "inundated_area_ha_gt_100m": round(cnt_100 * px_ha, 2),
                "max_depth_m": round(float(np.max(vals)), 3),
                "mean_wet_depth_m": round(float(np.mean(vals)), 3),
                "peak_velocity_ms": peak_vel,
                "peak_lon": round(float(peak_lon), 6),
                "peak_lat": round(float(peak_lat), 6),
            }
        )

    impacts.sort(
        key=lambda item: (
            item["inundated_area_ha_gt_050m"],
            item["inundated_area_ha_gt_010m"],
            item["max_depth_m"],
        ),
        reverse=True,
    )
    return impacts[:limit]


def _register_scenario_cog(
    db: Session,
    storage: StorageBackend,
    *,
    dataset: Any,
    asset_key: str,
    cog_path: Path,
    sha256: str,
    meta: dict[str, Any],
    app_env: str,
    sim_start: datetime,
    sim_end: datetime,
    job_id: UUID,
    actor_user_id: UUID | None,
) -> DataAsset:
    return _register_versioned_asset(
        db,
        storage,
        dataset=dataset,
        asset_key=asset_key,
        asset_type="cog",
        source_path=cog_path,
        app_env=app_env,
        sha256=sha256,
        size_bytes=int(meta["size_bytes"]),
        crs_epsg=meta["crs_epsg"],
        source_crs=meta["crs_wkt"],
        bbox_wgs84=meta["bbox_wgs84"],
        resolution_m=float(meta["pixel_size_m"]),
        acquisition_start=sim_start,
        acquisition_end=sim_end,
        acquired_at=utc_now(),
        job_id=job_id,
        parameters={"kind": asset_key},
        raster_metadata={
            "width": meta["width"],
            "height": meta["height"],
            "dtype": meta["dtype"],
            "nodata": meta["nodata"],
        },
        actor_user_id=actor_user_id,
    )


def import_hydrodynamic_scenario(
    db: Session,
    storage: StorageBackend,
    manifest_path: Path,
    *,
    app_env: str = "local",
    requested_by: UUID | None = None,
    force: bool = False,
) -> ScenarioImportResult:
    """Validate and import a standardized 2D hydrodynamic scenario into PostGIS & storage."""
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Manifest skenario tidak ditemukan: {manifest_path}")

    manifest: HydrodynamicScenarioManifest = load_scenario_manifest(manifest_path)
    base_dir = manifest_path.parent
    region = _get_region(db, manifest.region_code)

    job = start_job(
        db,
        job_type="scenario_import",
        parameters={
            "scenario_slug": manifest.slug,
            "engine_type": manifest.engine_type,
            "max_depth_sha256": manifest.max_depth_sha256,
        },
        requested_by=requested_by,
        force=force,
    )

    try:
        log_job_step(
            db,
            job_id=job.id,
            step="verify_cogs",
            message=(
                f"Memverifikasi SHA-256 & struktur COG skenario '{manifest.slug}' "
                f"({manifest.engine_type}, {len(manifest.frames)} frame)."
            ),
            progress=15.0,
        )

        depth_max_path = (base_dir / manifest.max_depth_filename).resolve()
        depth_meta = _verify_cog_file(depth_max_path, manifest.max_depth_sha256, "depth_max")

        vel_max_path: Path | None = None
        vel_meta: dict[str, Any] | None = None
        if manifest.max_velocity_filename and manifest.max_velocity_sha256:
            vel_max_path = (base_dir / manifest.max_velocity_filename).resolve()
            vel_meta = _verify_cog_file(
                vel_max_path, manifest.max_velocity_sha256, "velocity_max"
            )

        verified_frames: list[
            tuple[Any, Path, dict[str, Any], Path | None, dict[str, Any] | None]
        ] = []
        for frame in sorted(manifest.frames, key=lambda f: f.frame_index):
            fd_path = (base_dir / frame.depth_filename).resolve()
            fd_meta = _verify_cog_file(
                fd_path, frame.depth_sha256, f"frame_{frame.frame_index:03d}_depth"
            )
            fv_path: Path | None = None
            fv_meta: dict[str, Any] | None = None
            if frame.velocity_filename and frame.velocity_sha256:
                fv_path = (base_dir / frame.velocity_filename).resolve()
                fv_meta = _verify_cog_file(
                    fv_path, frame.velocity_sha256, f"frame_{frame.frame_index:03d}_vel"
                )
            verified_frames.append((frame, fd_path, fd_meta, fv_path, fv_meta))

        log_job_step(
            db,
            job_id=job.id,
            step="compute_stats",
            message="Menghitung statistik kedalaman maksimum & dampak per desa (EPSG:32748).",
            progress=40.0,
        )

        with rasterio.open(depth_max_path) as d_src:
            d_arr = d_src.read(1).astype(np.float32, copy=False)
            d_nodata = float(d_src.nodata) if d_src.nodata is not None else float(NODATA_F32)
        v_arr: np.ndarray | None = None
        if vel_max_path is not None:
            with rasterio.open(vel_max_path) as v_src:
                v_arr = v_src.read(1).astype(np.float32, copy=False)

        authoritative_stats = compute_depth_stats(
            d_arr,
            float(depth_meta["pixel_area_m2"]),
            wet_threshold_m=manifest.wet_depth_threshold_m,
            nodata=d_nodata,
            velocity_arr=v_arr,
        )
        summary_stats = {
            **manifest.summary_stats,
            "wet_cell_count": authoritative_stats.wet_cell_count,
            "max_depth_m": authoritative_stats.max_depth_m,
            "p95_depth_m": authoritative_stats.p95_depth_m,
            "mean_wet_depth_m": authoritative_stats.mean_wet_depth_m,
            "inundated_area_ha_gt_005m": authoritative_stats.inundated_area_ha_gt_005m,
            "inundated_area_ha_gt_010m": authoritative_stats.inundated_area_ha_gt_010m,
            "inundated_area_ha_gt_050m": authoritative_stats.inundated_area_ha_gt_050m,
            "inundated_area_ha_gt_100m": authoritative_stats.inundated_area_ha_gt_100m,
            "peak_velocity_ms": authoritative_stats.peak_velocity_ms,
        }

        village_impacts = _compute_village_impacts(
            db,
            region_id=region.id,
            depth_cog_path=depth_max_path,
            velocity_cog_path=vel_max_path,
            wet_threshold_m=manifest.wet_depth_threshold_m,
        )

        log_job_step(
            db,
            job_id=job.id,
            step="register_assets",
            message="Menyimpan COG ke storage allowlist TiTiler & mencatat metadata skenario.",
            progress=70.0,
        )

        dataset_slug = f"karawang-hydro2d-{manifest.slug}"
        dataset = _upsert_dataset(
            db,
            slug=dataset_slug,
            name=manifest.title,
            description=manifest.description or manifest.assumptions,
            provider=manifest.provider,
            source_type="derived",
            source_reference=f"{manifest.engine_type}:{manifest.engine_version} ({manifest.slug})",
            source_url=None,
            data_type="raster",
            data_origin="modeled",
            layer_group="flood_events_detection",
            spatial_resolution_m=manifest.grid_resolution_m,
            resolution_note=f"Grid 2D {manifest.grid_resolution_m:.0f} m ({manifest.engine_type})",
            temporal_resolution=f"Langkah waktu {manifest.timestep_seconds} detik",
            temporal_coverage_start=manifest.simulation_start,
            temporal_coverage_end=manifest.simulation_end,
            native_crs=f"EPSG:{manifest.crs_epsg}",
            units="m (kedalaman) / m/s (kecepatan)",
            license_text=manifest.license,
            license_url=None,
            citation=manifest.citation,
            limitations=manifest.limitations,
            visibility=manifest.visibility,
            prototype_source=manifest.prototype_source,
            bbox_wgs84=depth_meta["bbox_wgs84"],
            acquired_at=manifest.executed_at or utc_now(),
            actor_user_id=requested_by,
        )
        dataset.status = "available"
        dataset.quality_status = (
            "passed" if manifest.calibration_status == "calibrated_validated" else "warning"
        )
        db.flush()

        max_depth_asset = _register_scenario_cog(
            db,
            storage,
            dataset=dataset,
            asset_key="depth_max",
            cog_path=depth_max_path,
            sha256=manifest.max_depth_sha256,
            meta=depth_meta,
            app_env=app_env,
            sim_start=manifest.simulation_start,
            sim_end=manifest.simulation_end,
            job_id=job.id,
            actor_user_id=requested_by,
        )

        max_vel_asset: DataAsset | None = None
        if vel_max_path is not None and vel_meta is not None and manifest.max_velocity_sha256:
            max_vel_asset = _register_scenario_cog(
                db,
                storage,
                dataset=dataset,
                asset_key="velocity_max",
                cog_path=vel_max_path,
                sha256=manifest.max_velocity_sha256,
                meta=vel_meta,
                app_env=app_env,
                sim_start=manifest.simulation_start,
                sim_end=manifest.simulation_end,
                job_id=job.id,
                actor_user_id=requested_by,
            )

        methodology = _ensure_methodology(
            db,
            code="hydrodynamic_2d",
            version=(
                "v1-calibrated"
                if manifest.calibration_status == "calibrated_validated"
                else "v0-exploratory"
            ),
            limitations=manifest.limitations,
            doc_path="PRD_Flood_Intelligence_Kabupaten_Karawang.md",
            parameters={
                "engine_type": manifest.engine_type,
                "engine_version": manifest.engine_version,
                "grid_resolution_m": manifest.grid_resolution_m,
            },
        )

        val_status_map = {
            "uncalibrated": "unvalidated",
            "partially_calibrated": "partially_validated",
            "calibrated_validated": "validated",
        }
        analysis_run = AnalysisRun(
            methodology_id=methodology.id,
            region_id=region.id,
            job_id=job.id,
            analysis_type="hydrodynamic_2d",
            parameters={
                "scenario_slug": manifest.slug,
                "engine_type": manifest.engine_type,
                "engine_version": manifest.engine_version,
                "grid_resolution_m": manifest.grid_resolution_m,
                "calibration_status": manifest.calibration_status,
                "boundary_conditions": manifest.boundary_conditions,
            },
            period_start=manifest.simulation_start,
            period_end=manifest.simulation_end,
            status="completed",
            data_origin="modeled",
            validation_status=val_status_map[manifest.calibration_status],
            summary=summary_stats,
            limitations=manifest.limitations,
            created_by=requested_by,
        )
        db.add(analysis_run)
        db.flush()

        existing = db.execute(
            select(FloodScenario).where(FloodScenario.slug == manifest.slug)
        ).scalar_one_or_none()
        if existing is not None:
            if not force:
                raise ImportValidationError(
                    "scenario-exists",
                    f"Skenario '{manifest.slug}' sudah ada. Gunakan --force untuk memperbarui.",
                )
            db.delete(existing)
            db.flush()

        scenario = FloodScenario(
            region_id=region.id,
            analysis_run_id=analysis_run.id,
            dataset_id=dataset.id,
            slug=manifest.slug,
            title=manifest.title,
            description=manifest.description,
            engine_type=manifest.engine_type,
            engine_version=manifest.engine_version,
            scenario_category=manifest.scenario_category,
            calibration_status=manifest.calibration_status,
            is_operational=manifest.is_operational,
            grid_resolution_m=manifest.grid_resolution_m,
            crs_epsg=manifest.crs_epsg,
            vertical_datum=manifest.vertical_datum,
            simulation_start=manifest.simulation_start,
            simulation_end=manifest.simulation_end,
            timestep_seconds=manifest.timestep_seconds,
            boundary_conditions=manifest.boundary_conditions,
            assumptions=manifest.assumptions,
            limitations=manifest.limitations,
            validation_metrics=manifest.validation_metrics,
            summary_stats=summary_stats,
            village_impacts=village_impacts,
            max_depth_asset_id=max_depth_asset.id,
            max_velocity_asset_id=max_vel_asset.id if max_vel_asset else None,
            max_hazard_asset_id=None,
            bbox=_bbox_wkt(depth_meta["bbox_wgs84"]),
            visibility=manifest.visibility,
            prototype_source=manifest.prototype_source,
            is_current=True,
            created_by=requested_by,
        )
        db.add(scenario)
        db.flush()

        for frame, fd_path, fd_meta, fv_path, fv_meta in verified_frames:
            f_depth_asset = _register_scenario_cog(
                db,
                storage,
                dataset=dataset,
                asset_key=f"frame_{frame.frame_index:03d}_depth",
                cog_path=fd_path,
                sha256=frame.depth_sha256,
                meta=fd_meta,
                app_env=app_env,
                sim_start=frame.step_time,
                sim_end=frame.step_time,
                job_id=job.id,
                actor_user_id=requested_by,
            )
            f_vel_asset: DataAsset | None = None
            if fv_path is not None and fv_meta is not None and frame.velocity_sha256:
                f_vel_asset = _register_scenario_cog(
                    db,
                    storage,
                    dataset=dataset,
                    asset_key=f"frame_{frame.frame_index:03d}_velocity",
                    cog_path=fv_path,
                    sha256=frame.velocity_sha256,
                    meta=fv_meta,
                    app_env=app_env,
                    sim_start=frame.step_time,
                    sim_end=frame.step_time,
                    job_id=job.id,
                    actor_user_id=requested_by,
                )

            db.add(
                FloodScenarioFrame(
                    scenario_id=scenario.id,
                    frame_index=frame.frame_index,
                    step_time=frame.step_time,
                    offset_hours=frame.offset_hours,
                    depth_asset_id=f_depth_asset.id,
                    velocity_asset_id=f_vel_asset.id if f_vel_asset else None,
                    inundated_area_ha=frame.inundated_area_ha,
                    max_depth_m=frame.max_depth_m,
                )
            )
        db.flush()

        record_audit_log(
            db,
            actor_user_id=requested_by,
            action="scenario_imported",
            entity_type="flood_scenario",
            entity_id=str(scenario.id),
            details={
                "slug": scenario.slug,
                "engine_type": scenario.engine_type,
                "calibration_status": scenario.calibration_status,
                "is_operational": scenario.is_operational,
                "frames_loaded": len(verified_frames),
                "affected_villages_count": len(village_impacts),
                "max_depth_m": authoritative_stats.max_depth_m,
            },
        )

        complete_job(
            db,
            job=job,
            result_summary={
                "scenario_id": str(scenario.id),
                "scenario_slug": scenario.slug,
                "frames_loaded": len(verified_frames),
                "affected_villages_count": len(village_impacts),
                "max_depth_m": authoritative_stats.max_depth_m,
                "inundated_area_ha_gt_010m": authoritative_stats.inundated_area_ha_gt_010m,
            },
        )

        return ScenarioImportResult(
            job_id=job.id,
            analysis_run_id=analysis_run.id,
            dataset_id=dataset.id,
            scenario_id=scenario.id,
            scenario_slug=scenario.slug,
            engine_type=scenario.engine_type,
            calibration_status=scenario.calibration_status,
            is_operational=scenario.is_operational,
            frames_loaded=len(verified_frames),
            affected_villages_count=len(village_impacts),
            max_depth_m=authoritative_stats.max_depth_m,
            inundated_area_ha_gt_010m=authoritative_stats.inundated_area_ha_gt_010m,
        )
    except Exception as exc:
        err_code = (
            exc.error_code
            if isinstance(exc, ImportValidationError)
            else "scenario-import-failed"
        )
        fail_job(db, job=job, error_code=err_code, error_message=str(exc))
        raise
