"""REST API router for /api/v1/scenarios (FR-17 Tier C 2D Hydrodynamic Scenarios)."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Literal, cast
from uuid import UUID

import rasterio
from fastapi import APIRouter, Depends, Query, Request
from pyproj import Transformer
from sqlalchemy import select, text
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings
from app.core.database import get_db
from app.core.errors import AppError
from app.core.responses import ApiResponse
from app.geoprocessing.hydrodynamic.contract import (
    CalibrationStatus,
    EngineType,
    ScenarioCategory,
)
from app.modules.audit.service import record_audit_log
from app.modules.auth.dependencies import (
    require_csrf,
    require_internal_read_access,
    require_permission,
)
from app.modules.auth.permissions import Permission
from app.modules.auth.service import AuthenticatedPrincipal
from app.modules.catalog.models import DataAsset, Dataset
from app.modules.scenarios.models import FloodScenario, FloodScenarioFrame
from app.modules.scenarios.schemas import (
    ScenarioComparisonOut,
    ScenarioDetailOut,
    ScenarioFrameOut,
    ScenarioListOut,
    ScenarioPointQueryOut,
    ScenarioSummaryOut,
    ScenarioVillageDeltaOut,
    ScenarioVillageImpactOut,
    build_depth_tile_url,
    build_velocity_tile_url,
    calibration_disclaimer,
    classify_flood_hazard,
)
from app.storage.filesystem import FilesystemStorageBackend

router = APIRouter(prefix="/scenarios", tags=["scenarios"])


def _resolve_terrain_tile_info(db: Session) -> tuple[str | None, str | None]:
    """Return active DEMNAS 8 m (preferred), FABDEM, or GLO-30 Terrarium 3D terrain tile URL."""
    preferred_order = [
        "dem_demnas_detection_8m_32748",
        "dem_fabdem_detection_30m_32748",
        "dem_glo30_detection_30m_32748",
    ]
    rows = (
        db.execute(
            select(DataAsset)
            .join(Dataset, Dataset.id == DataAsset.dataset_id)
            .where(
                Dataset.slug == "karawang-dem-glo30-and-hand-merit",
                DataAsset.is_current.is_(True),
                DataAsset.status == "available",
                DataAsset.asset_key.in_(preferred_order),
            )
        )
        .scalars()
        .all()
    )
    if not rows:
        return (None, None)
    rows_sorted = sorted(
        rows,
        key=lambda a: (
            preferred_order.index(a.asset_key)
            if a.asset_key in preferred_order
            else len(preferred_order)
        ),
    )
    best = rows_sorted[0]
    url = f"/tiles/assets/{best.id}/terrain/{{z}}/{{x}}/{{y}}.png"
    if "demnas" in best.asset_key:
        note = "DEMNAS Resmi BIG v1.0 Float32 8 m (EGM2008)"
    elif "fabdem" in best.asset_key:
        note = "FABDEM V1-2 Bare-Earth DTM 30 m (EGM2008)"
    else:
        note = "Copernicus GLO-30 DSM 30 m"
    return (url, note)


def _extract_bbox_wgs84(db: Session, scenario_id: UUID) -> list[float] | None:
    row = db.execute(
        text(
            """
            SELECT ST_XMin(bbox), ST_YMin(bbox), ST_XMax(bbox), ST_YMax(bbox)
            FROM public.flood_scenarios
            WHERE id = :scenario_id AND bbox IS NOT NULL
            """
        ),
        {"scenario_id": str(scenario_id)},
    ).first()
    if row is None or any(v is None for v in row):
        return None
    return [
        round(float(row[0]), 6),
        round(float(row[1]), 6),
        round(float(row[2]), 6),
        round(float(row[3]), 6),
    ]


def _scenario_to_summary(
    scenario: FloodScenario,
    *,
    bbox_wgs84: list[float] | None,
    frame_count: int,
) -> ScenarioSummaryOut:
    return ScenarioSummaryOut(
        id=scenario.id,
        slug=scenario.slug,
        title=scenario.title,
        description=scenario.description,
        engine_type=cast(EngineType, scenario.engine_type),
        engine_version=scenario.engine_version,
        scenario_category=cast(ScenarioCategory, scenario.scenario_category),
        calibration_status=cast(CalibrationStatus, scenario.calibration_status),
        is_operational=scenario.is_operational,
        grid_resolution_m=float(scenario.grid_resolution_m),
        crs_epsg=int(scenario.crs_epsg),
        vertical_datum=scenario.vertical_datum,
        simulation_start=scenario.simulation_start,
        simulation_end=scenario.simulation_end,
        timestep_seconds=int(scenario.timestep_seconds),
        frame_count=frame_count,
        summary_stats=scenario.summary_stats or {},
        boundary_conditions=scenario.boundary_conditions or {},
        validation_metrics=scenario.validation_metrics or {},
        assumptions=scenario.assumptions,
        limitations=scenario.limitations,
        disclaimer=calibration_disclaimer(scenario.calibration_status, scenario.is_operational),
        max_depth_asset_id=scenario.max_depth_asset_id,
        max_depth_tile_url=build_depth_tile_url(scenario.max_depth_asset_id),
        max_velocity_asset_id=scenario.max_velocity_asset_id,
        max_velocity_tile_url=(
            build_velocity_tile_url(scenario.max_velocity_asset_id)
            if scenario.max_velocity_asset_id
            else None
        ),
        bbox_wgs84=bbox_wgs84,
        prototype_source=scenario.prototype_source,
        is_current=scenario.is_current,
        created_at=scenario.created_at,
    )


def _find_scenario(db: Session, slug_or_id: str) -> FloodScenario:
    stmt = select(FloodScenario).options(selectinload(FloodScenario.frames))
    try:
        parsed_uuid = UUID(slug_or_id)
        scenario = db.execute(stmt.where(FloodScenario.id == parsed_uuid)).scalar_one_or_none()
    except ValueError:
        scenario = db.execute(stmt.where(FloodScenario.slug == slug_or_id)).scalar_one_or_none()

    if scenario is None:
        raise AppError(
            status_code=404,
            title="Not Found",
            detail=f"Skenario hidrodinamika '{slug_or_id}' tidak ditemukan.",
            error_code="scenario-not-found",
        )
    return scenario


def _sample_cog_point(
    cog_path: Path,
    *,
    lon: float,
    lat: float,
) -> float | None:
    """Sample a single WGS84 coordinate directly from a Float32 COG."""
    with rasterio.open(cog_path) as src:
        crs = src.crs
        if crs is None:
            return None
        transformer = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
        x, y = transformer.transform(lon, lat)
        if not (
            src.bounds.left <= x <= src.bounds.right
            and src.bounds.bottom <= y <= src.bounds.top
        ):
            return None
        sampled = next(src.sample([(x, y)], indexes=1), None)
        if sampled is None or len(sampled) == 0:
            return None
        val = float(sampled[0])
        if not math.isfinite(val):
            return None
        if (
            src.nodata is not None
            and math.isfinite(float(src.nodata))
            and abs(val - float(src.nodata)) < 1e-4
        ):
            return None
        if val < 0.0:
            return None
        return round(val, 3)


@router.get("", response_model=ApiResponse[ScenarioListOut])
def list_scenarios(
    engine_type: Literal["sfincs", "hec_ras_2d", "anuga", "other"] | None = Query(default=None),
    calibration_status: CalibrationStatus | None = Query(default=None),
    include_archived: bool = Query(default=False),
    _principal: AuthenticatedPrincipal | None = Depends(require_internal_read_access),
    db: Session = Depends(get_db),
) -> ApiResponse[ScenarioListOut]:
    """List registered 2D hydrodynamic flood scenarios with honest calibration metadata."""
    stmt = (
        select(FloodScenario)
        .options(selectinload(FloodScenario.frames))
        .order_by(FloodScenario.created_at.desc())
    )
    if not include_archived:
        stmt = stmt.where(FloodScenario.is_current.is_(True))
    if engine_type is not None:
        stmt = stmt.where(FloodScenario.engine_type == engine_type)
    if calibration_status is not None:
        stmt = stmt.where(FloodScenario.calibration_status == calibration_status)

    scenarios = db.execute(stmt).scalars().all()
    items = [
        _scenario_to_summary(
            sc,
            bbox_wgs84=_extract_bbox_wgs84(db, sc.id),
            frame_count=len(sc.frames),
        )
        for sc in scenarios
    ]
    terrain_url, terrain_note = _resolve_terrain_tile_info(db)
    return ApiResponse(
        data=ScenarioListOut(
            items=items,
            total=len(items),
            terrain_tile_url=terrain_url,
            terrain_source_note=terrain_note,
        )
    )


@router.get("/{slug_or_id}", response_model=ApiResponse[ScenarioDetailOut])
def get_scenario_detail(
    slug_or_id: str,
    _principal: AuthenticatedPrincipal | None = Depends(require_internal_read_access),
    db: Session = Depends(get_db),
) -> ApiResponse[ScenarioDetailOut]:
    """Return full detail for a 2D scenario, including time-step frames and village impacts."""
    sc = _find_scenario(db, slug_or_id)
    summary = _scenario_to_summary(
        sc,
        bbox_wgs84=_extract_bbox_wgs84(db, sc.id),
        frame_count=len(sc.frames),
    )
    frames_out = [
        ScenarioFrameOut(
            frame_index=fr.frame_index,
            step_time=fr.step_time,
            offset_hours=float(fr.offset_hours),
            depth_asset_id=fr.depth_asset_id,
            depth_tile_url=build_depth_tile_url(fr.depth_asset_id),
            velocity_asset_id=fr.velocity_asset_id,
            velocity_tile_url=(
                build_velocity_tile_url(fr.velocity_asset_id) if fr.velocity_asset_id else None
            ),
            inundated_area_ha=(
                float(fr.inundated_area_ha) if fr.inundated_area_ha is not None else None
            ),
            max_depth_m=float(fr.max_depth_m) if fr.max_depth_m is not None else None,
        )
        for fr in sorted(sc.frames, key=lambda f: f.frame_index)
    ]
    impacts_out = [
        ScenarioVillageImpactOut(**item)
        for item in (sc.village_impacts or [])
        if isinstance(item, dict) and "village_name" in item
    ]
    terrain_url, terrain_note = _resolve_terrain_tile_info(db)
    return ApiResponse(
        data=ScenarioDetailOut(
            **summary.model_dump(),
            frames=frames_out,
            village_impacts=impacts_out,
            terrain_tile_url=terrain_url,
            terrain_source_note=terrain_note,
        )
    )


def _float_stat(data: dict[str, object] | None, key: str) -> float:
    if not isinstance(data, dict):
        return 0.0
    val = data.get(key)
    return float(val) if isinstance(val, (int, float)) else 0.0


def _pct_delta(base: float, target: float) -> float | None:
    if base <= 0.0:
        return None
    return round(((target - base) / base) * 100.0, 2)


def compute_scenario_comparison(
    baseline: FloodScenario,
    target: FloodScenario,
) -> ScenarioComparisonOut:
    """Compute regency-wide and per-village deltas between two 2D hydrodynamic scenarios."""
    b_stats = baseline.summary_stats or {}
    t_stats = target.summary_stats or {}

    b010 = _float_stat(b_stats, "inundated_area_ha_gt_010m")
    t010 = _float_stat(t_stats, "inundated_area_ha_gt_010m")
    b050 = _float_stat(b_stats, "inundated_area_ha_gt_050m")
    t050 = _float_stat(t_stats, "inundated_area_ha_gt_050m")
    b100 = _float_stat(b_stats, "inundated_area_ha_gt_100m")
    t100 = _float_stat(t_stats, "inundated_area_ha_gt_100m")
    b_max = _float_stat(b_stats, "max_depth_m")
    t_max = _float_stat(t_stats, "max_depth_m")

    b_bc = baseline.boundary_conditions or {}
    t_bc = target.boundary_conditions or {}
    b_cn_block = b_bc.get("scs_cn_infiltration") if isinstance(b_bc, dict) else None
    t_cn_block = t_bc.get("scs_cn_infiltration") if isinstance(t_bc, dict) else None

    b_cn = (
        float(b_cn_block["mean_cn_grid"])
        if isinstance(b_cn_block, dict) and isinstance(b_cn_block.get("mean_cn_grid"), (int, float))
        else None
    )
    t_cn = (
        float(t_cn_block["mean_cn_grid"])
        if isinstance(t_cn_block, dict) and isinstance(t_cn_block.get("mean_cn_grid"), (int, float))
        else None
    )
    b_smax = (
        float(b_cn_block["mean_smax_mm_grid"])
        if isinstance(b_cn_block, dict)
        and isinstance(b_cn_block.get("mean_smax_mm_grid"), (int, float))
        else None
    )
    t_smax = (
        float(t_cn_block["mean_smax_mm_grid"])
        if isinstance(t_cn_block, dict)
        and isinstance(t_cn_block.get("mean_smax_mm_grid"), (int, float))
        else None
    )

    lu_summary: dict[str, object] = {}
    if isinstance(t_cn_block, dict) and isinstance(t_cn_block.get("landuse_change_summary"), dict):
        lu_summary = dict(t_cn_block["landuse_change_summary"])
    elif isinstance(b_cn_block, dict) and isinstance(
        b_cn_block.get("landuse_change_summary"), dict
    ):
        lu_summary = dict(b_cn_block["landuse_change_summary"])

    b_villages: dict[str, dict[str, object]] = {
        str(v["area_id"]): v
        for v in (baseline.village_impacts or [])
        if isinstance(v, dict) and v.get("area_id")
    }
    t_villages: dict[str, dict[str, object]] = {
        str(v["area_id"]): v
        for v in (target.village_impacts or [])
        if isinstance(v, dict) and v.get("area_id")
    }
    all_ids = set(b_villages.keys()) | set(t_villages.keys())

    deltas: list[ScenarioVillageDeltaOut] = []
    increased_cnt = 0
    for aid in all_ids:
        bv = b_villages.get(aid) or {}
        tv = t_villages.get(aid) or {}
        ref = tv if tv else bv
        bv010 = _float_stat(bv, "inundated_area_ha_gt_010m")
        tv010 = _float_stat(tv, "inundated_area_ha_gt_010m")
        bv050 = _float_stat(bv, "inundated_area_ha_gt_050m")
        tv050 = _float_stat(tv, "inundated_area_ha_gt_050m")
        bv_max = _float_stat(bv, "max_depth_m")
        tv_max = _float_stat(tv, "max_depth_m")
        d010 = round(tv010 - bv010, 2)
        d050 = round(tv050 - bv050, 2)
        d_max = round(tv_max - bv_max, 3)
        if d010 > 0.0 or d050 > 0.0 or d_max > 0.01:
            increased_cnt += 1
        peak_lon_raw = ref.get("peak_lon")
        peak_lat_raw = ref.get("peak_lat")
        deltas.append(
            ScenarioVillageDeltaOut(
                area_id=aid,
                village_code=str(ref.get("village_code") or ""),
                village_name=str(ref.get("village_name") or ""),
                district_name=str(ref["district_name"]) if ref.get("district_name") else None,
                baseline_area_ha_gt_010m=round(bv010, 2),
                target_area_ha_gt_010m=round(tv010, 2),
                delta_area_ha_gt_010m=d010,
                baseline_area_ha_gt_050m=round(bv050, 2),
                target_area_ha_gt_050m=round(tv050, 2),
                delta_area_ha_gt_050m=d050,
                baseline_max_depth_m=round(bv_max, 3),
                target_max_depth_m=round(tv_max, 3),
                delta_max_depth_m=d_max,
                peak_lon=float(peak_lon_raw) if isinstance(peak_lon_raw, (int, float)) else None,
                peak_lat=float(peak_lat_raw) if isinstance(peak_lat_raw, (int, float)) else None,
            )
        )

    deltas.sort(
        key=lambda item: (
            -item.delta_area_ha_gt_010m,
            -item.delta_area_ha_gt_050m,
            -item.delta_max_depth_m,
            item.village_name,
        )
    )

    return ScenarioComparisonOut(
        baseline_slug=baseline.slug,
        baseline_title=baseline.title,
        target_slug=target.slug,
        target_title=target.title,
        baseline_area_ha_gt_010m=round(b010, 2),
        target_area_ha_gt_010m=round(t010, 2),
        delta_area_ha_gt_010m=round(t010 - b010, 2),
        delta_area_pct_gt_010m=_pct_delta(b010, t010),
        baseline_area_ha_gt_050m=round(b050, 2),
        target_area_ha_gt_050m=round(t050, 2),
        delta_area_ha_gt_050m=round(t050 - b050, 2),
        delta_area_pct_gt_050m=_pct_delta(b050, t050),
        baseline_area_ha_gt_100m=round(b100, 2),
        target_area_ha_gt_100m=round(t100, 2),
        delta_area_ha_gt_100m=round(t100 - b100, 2),
        delta_area_pct_gt_100m=_pct_delta(b100, t100),
        baseline_max_depth_m=round(b_max, 3),
        target_max_depth_m=round(t_max, 3),
        delta_max_depth_m=round(t_max - b_max, 3),
        baseline_mean_cn=round(b_cn, 2) if b_cn is not None else None,
        target_mean_cn=round(t_cn, 2) if t_cn is not None else None,
        delta_mean_cn=(
            round(t_cn - b_cn, 2) if (b_cn is not None and t_cn is not None) else None
        ),
        baseline_mean_smax_mm=round(b_smax, 2) if b_smax is not None else None,
        target_mean_smax_mm=round(t_smax, 2) if t_smax is not None else None,
        landuse_change_summary=lu_summary,
        villages_increased_count=increased_cnt,
        villages=deltas,
    )


@router.get("/{slug_or_id}/compare", response_model=ApiResponse[ScenarioComparisonOut])
def compare_scenarios(
    slug_or_id: str,
    baseline: str = Query(..., min_length=3, max_length=120),
    _principal: AuthenticatedPrincipal | None = Depends(require_internal_read_access),
    db: Session = Depends(get_db),
) -> ApiResponse[ScenarioComparisonOut]:
    """Compare a target 2D scenario (e.g. RTRW 2025 land-use change) against a baseline scenario."""
    target_sc = _find_scenario(db, slug_or_id)
    baseline_sc = _find_scenario(db, baseline)
    return ApiResponse(data=compute_scenario_comparison(baseline_sc, target_sc))


@router.get("/{slug_or_id}/point", response_model=ApiResponse[ScenarioPointQueryOut])
def query_scenario_point(
    slug_or_id: str,
    request: Request,
    lon: float = Query(..., ge=-180.0, le=180.0),
    lat: float = Query(..., ge=-90.0, le=90.0),
    frame_index: int | None = Query(default=None, ge=0),
    _principal: AuthenticatedPrincipal | None = Depends(require_internal_read_access),
    db: Session = Depends(get_db),
) -> ApiResponse[ScenarioPointQueryOut]:
    """Query exact simulated depth h (m) and velocity v (m/s) at a map coordinate."""
    sc = _find_scenario(db, slug_or_id)
    settings: Settings = request.app.state.settings
    storage = FilesystemStorageBackend(settings.storage_local_root)

    target_frame: FloodScenarioFrame | None = None
    if frame_index is not None:
        target_frame = next((f for f in sc.frames if f.frame_index == frame_index), None)
        if target_frame is None:
            raise AppError(
                status_code=404,
                title="Not Found",
                detail=f"Frame indeks {frame_index} tidak ditemukan pada skenario '{sc.slug}'.",
                error_code="scenario-frame-not-found",
            )
        depth_asset_id = target_frame.depth_asset_id
        vel_asset_id = target_frame.velocity_asset_id
    else:
        depth_asset_id = sc.max_depth_asset_id
        vel_asset_id = sc.max_velocity_asset_id

    depth_asset = db.get(DataAsset, depth_asset_id)
    if depth_asset is None or not depth_asset.storage_uri:
        raise AppError(
            status_code=404,
            title="Not Found",
            detail="Aset raster kedalaman skenario tidak tersedia di storage.",
            error_code="scenario-asset-missing",
        )

    depth_path = storage.resolve_local_path(depth_asset.storage_uri)
    depth_m = _sample_cog_point(depth_path, lon=lon, lat=lat)

    vel_ms: float | None = None
    if vel_asset_id is not None:
        vel_asset = db.get(DataAsset, vel_asset_id)
        if vel_asset is not None and vel_asset.storage_uri:
            vel_path = storage.resolve_local_path(vel_asset.storage_uri)
            if vel_path.is_file():
                vel_ms = _sample_cog_point(vel_path, lon=lon, lat=lat)

    is_wet = depth_m is not None and depth_m >= 0.05
    if not is_wet:
        depth_m = None
        vel_ms = None

    hv = round(depth_m * vel_ms, 3) if (depth_m is not None and vel_ms is not None) else None
    hazard_class, hazard_label = classify_flood_hazard(depth_m, vel_ms)

    return ApiResponse(
        data=ScenarioPointQueryOut(
            scenario_slug=sc.slug,
            lon=round(lon, 6),
            lat=round(lat, 6),
            frame_index=frame_index,
            step_time=target_frame.step_time if target_frame else None,
            is_wet=is_wet,
            depth_m=depth_m,
            velocity_ms=vel_ms,
            depth_velocity_product=hv,
            hazard_class=hazard_class,
            hazard_label=hazard_label,
            vertical_datum=sc.vertical_datum,
            calibration_status=cast(CalibrationStatus, sc.calibration_status),
            is_operational=sc.is_operational,
            disclaimer=calibration_disclaimer(sc.calibration_status, sc.is_operational),
        )
    )


@router.delete("/{scenario_id}", response_model=ApiResponse[dict[str, str]])
def archive_scenario(
    scenario_id: UUID,
    _csrf: None = Depends(require_csrf),
    principal: AuthenticatedPrincipal = Depends(require_permission(Permission.MANAGE_DATA)),
    db: Session = Depends(get_db),
) -> ApiResponse[dict[str, str]]:
    """Archive (soft-hide) a hydrodynamic scenario with full audit logging."""
    sc = db.get(FloodScenario, scenario_id)
    if sc is None:
        raise AppError(
            status_code=404,
            title="Not Found",
            detail=f"Skenario '{scenario_id}' tidak ditemukan.",
            error_code="scenario-not-found",
        )
    sc.is_current = False
    record_audit_log(
        db,
        actor_user_id=principal.id,
        action="scenario_archived",
        entity_type="flood_scenario",
        entity_id=str(sc.id),
        details={"slug": sc.slug, "engine_type": sc.engine_type},
    )
    db.commit()
    return ApiResponse(data={"status": "archived", "scenario_id": str(sc.id), "slug": sc.slug})
