"""Pydantic schemas for /api/v1/hotspots endpoints (FR-16, ADR-029)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

EvidenceClass = Literal["confirmed", "satellite_indicated", "reported", "topographic_potential"]
LandContext = Literal["settlement", "cropland", "aquaculture", "mixed", "other"]
ReviewStatus = Literal["unreviewed", "under_review", "confirmed", "rejected"]
VillageEvidenceProfile = Literal["e1_and_e2", "e1_only", "e2_reported_only"]


class HotspotExposureSummaryOut(BaseModel):
    buildings_count: int | None = None
    building_area_m2: float | None = None
    population_estimated: float | None = None
    facilities_count: int | None = None
    facility_breakdown: dict[str, int] = Field(default_factory=dict)
    is_estimate: bool = True
    source_note: str = "Perkiraan non-resmi: Open Buildings v3, WorldPop 100 m (2020), OSM."


class HotspotAreaOverlapOut(BaseModel):
    admin_area_id: str
    code: str
    name: str
    level: str
    overlap_ha: float


class HotspotExposedFacilityOut(BaseModel):
    id: str
    name: str | None = None
    facility_type: str
    village_name: str | None = None


class HotspotEvidenceItemOut(BaseModel):
    id: str
    evidence_type: str
    flood_event_id: str | None = None
    event_title: str | None = None
    event_start: str | None = None
    time_precision: str | None = None
    location_precision: str | None = None
    verification_status: str | None = None
    source_reference: str | None = None
    note: str | None = None
    linked_at: str


class HotspotReviewItemOut(BaseModel):
    id: str
    reviewer_id: str
    reviewer_name: str
    from_status: ReviewStatus
    to_status: ReviewStatus
    reason: str
    reviewed_at: str


class HotspotListItemOut(BaseModel):
    id: str
    hotspot_code: str
    evidence_class: EvidenceClass
    review_status: ReviewStatus
    land_context: LandContext
    within_region: bool
    area_m2: float
    area_ha: float
    observation_count: int | None = None
    detection_count: int | None = None
    frequency_ratio: float | None = None
    frequency_label: str | None = None
    first_detected_at: str | None = None
    last_detected_at: str | None = None
    reported_event_count: int
    primary_village: str | None = None
    primary_district: str | None = None
    centroid: list[float]
    bbox: list[float]
    land_fractions: dict[str, float]
    physical_indicators: dict[str, Any]
    exposure_summary: HotspotExposureSummaryOut
    flags: list[str]
    explanation: str


class HotspotDetailOut(HotspotListItemOut):
    analysis_run_id: str
    methodology_code: str
    methodology_version: str
    validation_status: str
    areas: list[HotspotAreaOverlapOut]
    exposed_facilities: list[HotspotExposedFacilityOut]
    evidence: list[HotspotEvidenceItemOut]
    reviews: list[HotspotReviewItemOut]


class HotspotSummaryOut(BaseModel):
    within_region_total: int
    active_total: int
    settlement_and_mixed_active: int
    cropland_active: int
    by_evidence_class: dict[str, int]
    by_land_context: dict[str, int]
    by_review_status: dict[str, int]
    note: str


class HotspotReviewCreateIn(BaseModel):
    to_status: ReviewStatus
    reason: str = Field(min_length=5, max_length=1000)


class HotspotReviewCreateOut(BaseModel):
    review: HotspotReviewItemOut
    hotspot: HotspotDetailOut


class VillageRankingItemOut(BaseModel):
    rank: int
    admin_area_id: str
    village_code: str
    village_name: str
    district_id: str | None = None
    district_name: str
    village_area_km2: float | None = None
    bbox: list[float] | None = None
    hotspot_count: int
    confirmed_count: int
    hotspot_area_ha: float
    verified_event_count: int = 0
    precise_event_count: int = 0
    latest_event_at: str | None = None
    evidence_profile: VillageEvidenceProfile = "e1_only"
    exposed_buildings: int | None = None
    total_buildings_in_village: int | None = None
    exposed_building_area_m2: float | None = None
    exposed_population: float | None = None
    total_population_in_village: float | None = None
    exposed_facilities: int | None = None
    total_facilities_in_village: int | None = None
    is_estimate: bool = True
    prototype_source: bool = True
