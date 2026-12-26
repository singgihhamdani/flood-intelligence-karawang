"""Pydantic schemas for /api/v1/flood-events endpoints (CRUD + verification)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

LocationPrecision = Literal["exact", "approximate", "street", "village", "district", "regency"]
TimePrecision = Literal["exact", "date", "month", "year", "unknown"]
EventSourceType = Literal[
    "bpbd", "bnpb", "pemda", "field_survey", "news_media", "community", "other"
]
EventVerificationStatus = Literal["unverified", "under_review", "verified", "rejected"]


class FloodEventCreateIn(BaseModel):
    title: str = Field(min_length=3, max_length=240)
    event_start: datetime
    event_end: datetime | None = None
    time_precision: TimePrecision = "date"
    location_precision: LocationPrecision = "exact"
    lon: float | None = Field(default=None, ge=95.0, le=141.0)
    lat: float | None = Field(default=None, ge=-11.5, le=6.5)
    admin_area_id: UUID | None = None
    location_description: str | None = Field(default=None, max_length=400)
    description: str | None = Field(default=None, max_length=2000)
    source_type: EventSourceType = "field_survey"
    source_reference: str = Field(min_length=2, max_length=300)
    source_url: str | None = Field(default=None, max_length=500)
    reported_depth_cm: float | None = Field(default=None, ge=0.0, le=1000.0)
    reported_impacts: dict[str, Any] = Field(default_factory=dict)
    verification_status: EventVerificationStatus = "unverified"


class FloodEventUpdateIn(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=240)
    event_start: datetime | None = None
    event_end: datetime | None = None
    time_precision: TimePrecision | None = None
    location_precision: LocationPrecision | None = None
    lon: float | None = Field(default=None, ge=95.0, le=141.0)
    lat: float | None = Field(default=None, ge=-11.5, le=6.5)
    location_description: str | None = Field(default=None, max_length=400)
    description: str | None = Field(default=None, max_length=2000)
    source_type: EventSourceType | None = None
    source_reference: str | None = Field(default=None, min_length=2, max_length=300)
    source_url: str | None = Field(default=None, max_length=500)
    reported_depth_cm: float | None = Field(default=None, ge=0.0, le=1000.0)
    verification_status: EventVerificationStatus | None = None
    verification_note: str | None = Field(default=None, max_length=500)


class FloodEventVerifyIn(BaseModel):
    verification_status: EventVerificationStatus
    verification_note: str | None = Field(default=None, max_length=500)


class FloodEventOut(BaseModel):
    id: str
    title: str
    event_start: str
    event_end: str | None = None
    time_precision: str
    location_precision: str
    location_description: str | None = None
    description: str | None = None
    source_type: str
    source_reference: str
    source_url: str | None = None
    reported_depth_cm: float | None = None
    reported_impacts: dict[str, Any]
    verification_status: str
    verified_by_name: str | None = None
    verified_at: str | None = None
    verification_note: str | None = None
    data_origin: str
    centroid: list[float] | None = None
    area_names: list[str]
    linked_hotspot_count: int = 0
    created_at: str


class FloodEventCreateResultOut(BaseModel):
    event: FloodEventOut
    linked_area_count: int
    linked_hotspot_ids: list[str]
    promoted_hotspot_ids: list[str]
    link_policy_note: str


class FloodEventDeleteOut(BaseModel):
    id: str
    deleted: bool
    recomputed_hotspot_count: int


class FloodReplayMonthOut(BaseModel):
    month: str
    event_count: int
    verified_count: int
    precise_count: int
    affected_villages_count: int
    top_areas: list[str]
    max_depth_cm: float | None = None
    avg_depth_cm: float | None = None
    bbox: list[float] | None = None
    rainfall_total_mm: float | None = None
    rainfall_max_daily_mm: float | None = None
    rainfall_days: int = 0


class FloodReplayTimelineOut(BaseModel):
    region_code: str
    total_events: int
    verified_events: int
    rainfall_min_date: str | None = None
    rainfall_max_date: str | None = None
    rainfall_source_note: str
    frames: list[FloodReplayMonthOut]
