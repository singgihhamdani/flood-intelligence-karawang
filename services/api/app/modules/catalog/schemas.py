"""Schemas for /api/v1/layers map layer registry (9 canonical groups, DATABASE_DESIGN §4)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

LayerGroupCode = Literal[
    "administrative",
    "rivers_hydrology",
    "elevation_terrain",
    "rainfall",
    "satellite_imagery",
    "flood_events_detection",
    "inundation_hotspots",
    "buildings_population",
    "risk_exposure",
]

LayerType = Literal["geojson", "vector_tiles", "raster_tiles", "gee_tiles"]

LayerStatus = Literal[
    "draft", "processing", "available", "stale", "failed", "archived", "unavailable"
]

DataOrigin = Literal[
    "observed",
    "reported",
    "satellite_estimate",
    "processed",
    "modeled",
    "demo",
]


class LegendItem(BaseModel):
    label: str
    color: str
    swatch: Literal["fill", "line", "point", "gradient"] = "fill"
    description: str | None = None


class LayerLegend(BaseModel):
    title: str
    unit: str | None = None
    items: list[LegendItem] = Field(default_factory=list)


class LayerGroupOut(BaseModel):
    code: LayerGroupCode
    label: str
    description: str
    sort_order: int


class MapLayerOut(BaseModel):
    """Map layer contract consumed by Map Explorer (layer manager, legend, metadata panel)."""

    id: str
    slug: str
    name: str
    group_code: LayerGroupCode
    layer_type: LayerType
    status: LayerStatus
    data_origin: DataOrigin
    prototype_source: bool = True
    is_demo: bool = False
    visibility: Literal["internal", "public"] = "internal"
    source_provider: str
    source_reference: str | None = None
    resolution_note: str
    period_note: str
    updated_at: str | None = None
    license: str
    limitations: str
    unavailable_reason: str | None = None
    default_visible: bool = False
    default_opacity: float = Field(default=0.8, ge=0.0, le=1.0)
    is_temporal: bool = False
    min_zoom: float = 0.0
    max_zoom: float = 20.0
    sort_order: int = 0
    source_config: dict[str, Any] = Field(default_factory=dict)
    style: dict[str, Any] = Field(default_factory=dict)
    legend: LayerLegend


class LayerRegistryOut(BaseModel):
    groups: list[LayerGroupOut]
    layers: list[MapLayerOut]
