"""Pydantic schemas for administrative areas list, search, and detail endpoints."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel


class AreaSummaryOut(BaseModel):
    id: UUID
    code: str
    name: str
    level: str
    village_type: str | None = None
    parent_id: UUID | None = None
    parent_name: str | None = None
    area_km2: float | None = None
    bbox: list[float] | None = None


class AreaDetailOut(AreaSummaryOut):
    child_count: int = 0
    source_asset_id: UUID
    prototype_source: bool = True
