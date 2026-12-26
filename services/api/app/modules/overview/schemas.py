"""Data-truthful schemas for GET /api/v1/overview (PRD FR-02, ARCHITECTURE §1 & §5.5)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

DataOrigin = Literal[
    "observed",
    "reported",
    "satellite_estimate",
    "processed",
    "modeled",
    "demo",
]
IndicatorStatus = Literal["available", "stale", "unavailable"]


class OverviewRegionRef(BaseModel):
    code: str
    name: str
    metric_epsg: int
    timezone: str


class OverviewFreshness(BaseModel):
    status: IndicatorStatus
    last_updated_at: str | None = None
    available_datasets: int
    total_planned_datasets: int
    note: str


class OverviewIndicator(BaseModel):
    """Single KPI card contract — never returns a synthetic 0 when status is unavailable."""

    key: str
    label: str
    status: IndicatorStatus
    value: float | int | None = None
    unit: str | None = None
    period: str | None = None
    source: str | None = None
    data_origin: DataOrigin | None = None
    prototype_source: bool = False
    updated_at: str | None = None
    unavailable_reason: str | None = None


class OverviewVillageRankItem(BaseModel):
    area_id: str
    village_name: str
    district_name: str
    hotspot_count: int
    hotspot_area_ha: float | None = None
    verified_event_count: int = 0
    evidence_profile: Literal["e1_and_e2", "e1_only", "e2_reported_only"] = "e1_only"
    exposed_buildings: int | None = None
    exposed_population: float | None = None
    exposed_facilities: int | None = None
    bbox: list[float] | None = None


class OverviewTopVillages(BaseModel):
    status: IndicatorStatus
    items: list[OverviewVillageRankItem]
    unavailable_reason: str | None = None


class OverviewPendingReviews(BaseModel):
    status: IndicatorStatus
    count: int | None = None
    total_including_cropland: int | None = None
    unavailable_reason: str | None = None


class OverviewOut(BaseModel):
    region: OverviewRegionRef
    prototype_mode: bool
    prototype_notice: str
    freshness: OverviewFreshness
    indicators: list[OverviewIndicator]
    top_villages: OverviewTopVillages
    pending_reviews: OverviewPendingReviews
