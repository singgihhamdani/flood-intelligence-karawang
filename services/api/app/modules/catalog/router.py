"""Router for GET /api/v1/layers and GET /api/v1/layers/{slug}."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

from app.core.config import Settings
from app.core.errors import AppError
from app.core.responses import ApiResponse
from app.modules.catalog.registry import (
    LAYER_GROUPS,
    build_demo_grid_geojson,
    get_p1_layer_registry,
)
from app.modules.catalog.schemas import LayerRegistryOut, MapLayerOut

router = APIRouter(prefix="/layers", tags=["layers"])


@router.get("", response_model=ApiResponse[LayerRegistryOut])
def list_layers(request: Request) -> ApiResponse[LayerRegistryOut]:
    """Return the 9 canonical layer groups and honest P1 layer metadata registry."""
    settings: Settings = request.app.state.settings
    layers = get_p1_layer_registry(allow_demo_data=settings.allow_demo_data)
    return ApiResponse(
        data=LayerRegistryOut(
            groups=list(LAYER_GROUPS),
            layers=layers,
        )
    )


@router.get("/demo-karawang-test-grid-1km/geojson")
def get_demo_grid_geojson(request: Request) -> dict[str, Any]:
    """Serve synthetic DEMO DATA GeoJSON strictly when ALLOW_DEMO_DATA=true (ADR-010)."""
    settings: Settings = request.app.state.settings
    if not settings.allow_demo_data:
        raise AppError(
            status_code=404,
            title="Not Found",
            detail="Demo layer is disabled (ALLOW_DEMO_DATA=false).",
            error_code="demo-data-disabled",
        )
    return build_demo_grid_geojson()


@router.get("/{slug}", response_model=ApiResponse[MapLayerOut])
def get_layer(slug: str, request: Request) -> ApiResponse[MapLayerOut]:
    """Return metadata for a single layer slug or RFC 9457 404 if not found."""
    settings: Settings = request.app.state.settings
    layers = get_p1_layer_registry(allow_demo_data=settings.allow_demo_data)
    for layer in layers:
        if layer.slug == slug:
            return ApiResponse(data=layer)
    raise AppError(
        status_code=404,
        title="Not Found",
        detail=f"Layer with slug '{slug}' was not found.",
        error_code="layer-not-found",
    )
