"""Pydantic schemas for /api/v1/exposure endpoints."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class ExposureScopeTotalsOut(BaseModel):
    land_scope: Literal["settlement_and_mixed", "all_active"]
    buildings: int
    building_area_m2: float
    population_estimated: float
    facilities: int
    total_buildings_in_aoi: int
    total_population_in_aoi: float
    total_facilities_in_aoi: int


class ExposureSummaryOut(BaseModel):
    status: Literal["available", "unavailable"]
    analysis_run_id: str | None = None
    computed_at: str | None = None
    validation_status: str = "unvalidated"
    is_estimate: bool = True
    prototype_source: bool = True
    limitations: str
    settlement_and_mixed: ExposureScopeTotalsOut | None = None
    all_active: ExposureScopeTotalsOut | None = None
