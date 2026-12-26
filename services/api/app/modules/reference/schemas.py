"""Pydantic schemas for reference rivers and critical_facilities CRUD/verification."""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

FacilityType = Literal[
    "school",
    "hospital",
    "puskesmas",
    "clinic",
    "fire_station",
    "police",
    "government_office",
    "evacuation_site",
    "other",
]

FacilityVerificationStatus = Literal["unverified", "verified"]


class RiverOut(BaseModel):
    id: UUID
    name: str | None = None
    river_class: str | None = None
    length_km: float | None = None
    source_feature_id: str | None = None


class FacilityOut(BaseModel):
    id: UUID
    name: str | None = None
    facility_type: str
    verification_status: str
    admin_area_id: UUID | None = None
    admin_area_name: str | None = None
    in_admin_region: bool = False
    source_feature_id: str | None = None
    lon: float | None = None
    lat: float | None = None
    verification_note: str | None = None
    verified_by: str | None = None
    verified_at: str | None = None
    manual_override: bool = False
    updated_at: str | None = None


class FacilityCreateIn(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    facility_type: FacilityType
    lon: float = Field(..., ge=-180.0, le=180.0)
    lat: float = Field(..., ge=-90.0, le=90.0)
    verification_status: FacilityVerificationStatus = "verified"
    verification_note: str | None = Field(default=None, max_length=500)


class FacilityUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    facility_type: FacilityType | None = None
    lon: float | None = Field(default=None, ge=-180.0, le=180.0)
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    verification_status: FacilityVerificationStatus | None = None
    verification_note: str | None = Field(default=None, max_length=500)


class FacilityVerifyIn(BaseModel):
    verification_status: FacilityVerificationStatus
    verification_note: str | None = Field(default=None, max_length=500)


class FacilityBulkVerifyIn(BaseModel):
    facility_ids: list[UUID] = Field(..., min_length=1, max_length=100)
    verification_status: FacilityVerificationStatus
    verification_note: str | None = Field(default=None, max_length=500)


class FacilityBulkVerifyOut(BaseModel):
    updated_count: int
    verification_status: FacilityVerificationStatus
    updated_ids: list[UUID]


class FacilityDeleteOut(BaseModel):
    id: UUID
    is_current: bool
    deactivated_at: str
