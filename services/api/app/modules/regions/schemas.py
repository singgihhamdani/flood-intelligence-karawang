"""Schemas for active region configuration endpoint."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from app.core.region_config import RegionViewConfig


class RegionCurrentOut(BaseModel):
    """Active deployment region configuration returned by GET /api/v1/regions/current."""

    code: str
    name: str
    province: str
    metric_epsg: int
    metric_crs_name: str
    timezone: str
    admin_hierarchy: list[str]
    default_view: RegionViewConfig
    hydro_view: RegionViewConfig
    prototype_mode: bool
    prototype_disclaimer: str
    terrain_tile_url: str | None = None
    settings: dict[str, Any]
