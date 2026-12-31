"""Pydantic response schemas and hazard classification helpers for /api/v1/scenarios."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.geoprocessing.hydrodynamic.contract import (
    CalibrationStatus,
    EngineType,
    ScenarioCategory,
)

HazardClass = Literal["dry", "low", "moderate", "high", "extreme"]


def build_depth_tile_url(asset_id: UUID) -> str:
    """Allowlisted TiTiler raster URL for Float32 flood depth (0.05-2.5 m, YlGnBu)."""
    return (
        f"/tiles/assets/{asset_id}/tiles/WebMercatorQuad/{{z}}/{{x}}/{{y}}.png"
        "?rescale=0.05,2.5&colormap_name=ylgnbu"
    )


def build_velocity_tile_url(asset_id: UUID) -> str:
    """Allowlisted TiTiler raster URL for Float32 flow velocity (0.05-2.0 m/s, Plasma)."""
    return (
        f"/tiles/assets/{asset_id}/tiles/WebMercatorQuad/{{z}}/{{x}}/{{y}}.png"
        "?rescale=0.05,2.0&colormap_name=plasma"
    )


def classify_flood_hazard(
    depth_m: float | None,
    velocity_ms: float | None = None,
    *,
    wet_threshold_m: float = 0.05,
) -> tuple[HazardClass, str]:
    """Classify depth + depth-velocity product into standard flood hazard tiers."""
    if depth_m is None or depth_m < wet_threshold_m:
        return ("dry", "Kering / Tidak Tergenang")

    hv = depth_m * velocity_ms if (velocity_ms is not None and velocity_ms >= 0.0) else 0.0
    if depth_m >= 1.50 or hv >= 1.00:
        return ("extreme", "Sangat Tinggi (>= 1,5 m atau h·v >= 1,0 m²/s)")
    if depth_m >= 0.75 or hv >= 0.50:
        return ("high", "Tinggi (0,75–1,5 m)")
    if depth_m >= 0.30 or hv >= 0.25:
        return ("moderate", "Sedang (0,30–0,75 m)")
    return ("low", "Rendah / Dangkal (0,05–0,30 m)")


def calibration_disclaimer(calibration_status: str, is_operational: bool) -> str:
    """Return an explicit scientific honesty disclaimer for scenario readouts."""
    if calibration_status == "calibrated_validated" and is_operational:
        return (
            "Hasil simulasi hidrodinamika 2D terkalibrasi dan tervalidasi; "
            "tetap merujuk pedoman resmi BPBD/BBWS Citarum untuk keputusan lapangan."
        )
    if calibration_status == "partially_calibrated":
        return (
            "SIMULASI KALIBRASI PARSIAL (NON-OPERASIONAL): Hanya untuk analisis teknis "
            "dan perbandingan relatif; belum memenuhi validasi penuh BBWS/BPBD."
        )
    return (
        "SIMULASI EKSPLORASI BELUM TERKALIBRASI (NON-OPERASIONAL): Nilai kedalaman dan "
        "kecepatan berasal dari solver hidrodinamika 2D dengan data terbuka tanpa seri "
        "debit/TMA resmi BBWS Citarum (D-11/D-20) dan penampang tanggul (D-21). "
        "Tidak boleh dijadikan acuan evakuasi operasional atau penetapan zona hukum."
    )


class ScenarioFrameOut(BaseModel):
    frame_index: int
    step_time: datetime
    offset_hours: float
    depth_asset_id: UUID
    depth_tile_url: str
    velocity_asset_id: UUID | None = None
    velocity_tile_url: str | None = None
    inundated_area_ha: float | None = None
    max_depth_m: float | None = None


class ScenarioVillageImpactOut(BaseModel):
    area_id: str
    village_code: str
    village_name: str
    district_name: str | None = None
    inundated_area_ha_gt_005m: float
    inundated_area_ha_gt_010m: float
    inundated_area_ha_gt_050m: float
    inundated_area_ha_gt_100m: float
    max_depth_m: float
    mean_wet_depth_m: float
    peak_velocity_ms: float | None = None
    peak_lon: float | None = None
    peak_lat: float | None = None


class ScenarioSummaryOut(BaseModel):
    id: UUID
    slug: str
    title: str
    description: str | None = None
    engine_type: EngineType
    engine_version: str
    scenario_category: ScenarioCategory
    calibration_status: CalibrationStatus
    is_operational: bool
    grid_resolution_m: float
    crs_epsg: int
    vertical_datum: str
    simulation_start: datetime
    simulation_end: datetime
    timestep_seconds: int
    frame_count: int
    summary_stats: dict[str, Any] = Field(default_factory=dict)
    boundary_conditions: dict[str, Any] = Field(default_factory=dict)
    validation_metrics: dict[str, Any] = Field(default_factory=dict)
    assumptions: str
    limitations: str
    disclaimer: str
    max_depth_asset_id: UUID
    max_depth_tile_url: str
    max_velocity_asset_id: UUID | None = None
    max_velocity_tile_url: str | None = None
    bbox_wgs84: list[float] | None = None
    prototype_source: bool
    is_current: bool
    created_at: datetime


class ScenarioListOut(BaseModel):
    items: list[ScenarioSummaryOut]
    total: int
    terrain_tile_url: str | None = None
    terrain_source_note: str | None = None


class ScenarioDetailOut(ScenarioSummaryOut):
    frames: list[ScenarioFrameOut] = Field(default_factory=list)
    village_impacts: list[ScenarioVillageImpactOut] = Field(default_factory=list)
    terrain_tile_url: str | None = None
    terrain_source_note: str | None = None


class ScenarioPointQueryOut(BaseModel):
    scenario_slug: str
    lon: float
    lat: float
    frame_index: int | None = None
    step_time: datetime | None = None
    is_wet: bool
    depth_m: float | None = None
    velocity_ms: float | None = None
    depth_velocity_product: float | None = None
    hazard_class: HazardClass
    hazard_label: str
    vertical_datum: str
    calibration_status: CalibrationStatus
    is_operational: bool
    disclaimer: str


class ScenarioVillageDeltaOut(BaseModel):
    area_id: str
    village_code: str
    village_name: str
    district_name: str | None = None
    baseline_area_ha_gt_010m: float
    target_area_ha_gt_010m: float
    delta_area_ha_gt_010m: float
    baseline_area_ha_gt_050m: float
    target_area_ha_gt_050m: float
    delta_area_ha_gt_050m: float
    baseline_max_depth_m: float
    target_max_depth_m: float
    delta_max_depth_m: float
    peak_lon: float | None = None
    peak_lat: float | None = None


class ScenarioComparisonOut(BaseModel):
    baseline_slug: str
    baseline_title: str
    target_slug: str
    target_title: str
    baseline_area_ha_gt_010m: float
    target_area_ha_gt_010m: float
    delta_area_ha_gt_010m: float
    delta_area_pct_gt_010m: float | None = None
    baseline_area_ha_gt_050m: float
    target_area_ha_gt_050m: float
    delta_area_ha_gt_050m: float
    delta_area_pct_gt_050m: float | None = None
    baseline_area_ha_gt_100m: float
    target_area_ha_gt_100m: float
    delta_area_ha_gt_100m: float
    delta_area_pct_gt_100m: float | None = None
    baseline_max_depth_m: float
    target_max_depth_m: float
    delta_max_depth_m: float
    baseline_mean_cn: float | None = None
    target_mean_cn: float | None = None
    delta_mean_cn: float | None = None
    baseline_mean_smax_mm: float | None = None
    target_mean_smax_mm: float | None = None
    landuse_change_summary: dict[str, Any] = Field(default_factory=dict)
    villages_increased_count: int
    villages: list[ScenarioVillageDeltaOut] = Field(default_factory=list)
