"""Router for GET /api/v1/layers and GET /api/v1/layers/{slug} (DB-backed + honest fallback)."""

from __future__ import annotations

from typing import Any, Literal, cast

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings
from app.core.database import get_db
from app.core.errors import AppError
from app.core.responses import ApiResponse
from app.modules.auth.dependencies import require_internal_read_access
from app.modules.auth.service import AuthenticatedPrincipal
from app.modules.catalog.models import MapLayer
from app.modules.catalog.registry import (
    LAYER_GROUPS,
    build_demo_grid_geojson,
    get_p1_layer_registry,
)
from app.modules.catalog.schemas import (
    DataOrigin,
    LayerGroupCode,
    LayerLegend,
    LayerRegistryOut,
    LayerStatus,
    LayerType,
    LegendItem,
    MapLayerOut,
)

router = APIRouter(prefix="/layers", tags=["layers"])


def _format_period(start: Any, end: Any, temporal_res: str | None) -> str:
    if start is not None and end is not None:
        return f"{start.strftime('%Y-%m-%d')} s.d. {end.strftime('%Y-%m-%d')}"
    if end is not None:
        return f"Snapshot {end.strftime('%Y-%m-%d')}"
    if temporal_res == "static":
        return "Statis"
    return temporal_res or "Statis"


def _db_layer_to_out(layer: MapLayer) -> MapLayerOut:
    ds = layer.dataset
    raw_legend = layer.legend or {}
    legend_items = [
        LegendItem(**item)
        for item in raw_legend.get("items", [])
        if isinstance(item, dict) and "label" in item and "color" in item
    ]
    legend = LayerLegend(
        title=str(raw_legend.get("title") or layer.name),
        unit=raw_legend.get("unit"),
        items=legend_items,
    )
    updated_dt = ds.last_processed_at or layer.updated_at
    return MapLayerOut(
        id=str(layer.id),
        slug=layer.slug,
        name=layer.name,
        group_code=cast(LayerGroupCode, layer.group_code),
        layer_type=cast(LayerType, layer.layer_type),
        status=cast(LayerStatus, layer.status),
        data_origin=cast(DataOrigin, ds.data_origin),
        prototype_source=ds.prototype_source,
        is_demo=ds.is_demo,
        visibility=cast(Literal["internal", "public"], layer.visibility),
        source_provider=ds.provider,
        source_reference=ds.source_reference,
        resolution_note=ds.resolution_note
        or (
            f"{ds.spatial_resolution_m:.0f} m" if ds.spatial_resolution_m else "Sesuai data sumber"
        ),
        period_note=_format_period(
            ds.temporal_coverage_start, ds.temporal_coverage_end, ds.temporal_resolution
        ),
        updated_at=updated_dt.isoformat() if updated_dt is not None else None,
        license=ds.license,
        limitations=ds.limitations or "Data prototype; belum divalidasi lapangan.",
        unavailable_reason=None if layer.status in {"available", "stale"} else "Layer belum aktif.",
        default_visible=layer.default_visible,
        default_opacity=layer.default_opacity,
        is_temporal=layer.is_temporal,
        min_zoom=layer.min_zoom,
        max_zoom=layer.max_zoom,
        sort_order=layer.sort_order,
        source_config=layer.source_config,
        style=layer.style,
        legend=legend,
    )


def _load_merged_layers(
    db: Session, *, allow_demo_data: bool, query_db: bool = True
) -> list[MapLayerOut]:
    """Merge live DB map_layers on top of planned baseline layers."""
    baseline = get_p1_layer_registry(allow_demo_data=allow_demo_data)
    by_slug: dict[str, MapLayerOut] = {layer.slug: layer for layer in baseline}

    if query_db:
        try:
            db_layers = (
                db.execute(
                    select(MapLayer)
                    .options(selectinload(MapLayer.dataset))
                    .where(MapLayer.status.in_(("available", "stale")))
                    .order_by(MapLayer.sort_order.asc(), MapLayer.slug.asc())
                )
                .scalars()
                .all()
            )
            for db_layer in db_layers:
                if db_layer.dataset.is_demo and not allow_demo_data:
                    continue
                by_slug[db_layer.slug] = _db_layer_to_out(db_layer)
        except SQLAlchemyError:
            db.rollback()

    return sorted(by_slug.values(), key=lambda item: (item.sort_order, item.slug))


@router.get("", response_model=ApiResponse[LayerRegistryOut])
def list_layers(
    request: Request,
    _principal: AuthenticatedPrincipal | None = Depends(require_internal_read_access),
    db: Session = Depends(get_db),
) -> ApiResponse[LayerRegistryOut]:
    """Return the 9 canonical layer groups and live DB-merged layer metadata registry."""
    settings: Settings = request.app.state.settings
    layers = _load_merged_layers(
        db,
        allow_demo_data=settings.allow_demo_data,
        query_db=isinstance(request.app.state.db_engine, Engine),
    )
    return ApiResponse(
        data=LayerRegistryOut(
            groups=list(LAYER_GROUPS),
            layers=layers,
        )
    )


@router.get("/demo-karawang-test-grid-1km/geojson")
def get_demo_grid_geojson(
    request: Request,
    _principal: AuthenticatedPrincipal | None = Depends(require_internal_read_access),
) -> dict[str, Any]:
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
def get_layer(
    slug: str,
    request: Request,
    _principal: AuthenticatedPrincipal | None = Depends(require_internal_read_access),
    db: Session = Depends(get_db),
) -> ApiResponse[MapLayerOut]:
    """Return metadata for a single layer slug or RFC 9457 404 if not found."""
    settings: Settings = request.app.state.settings
    layers = _load_merged_layers(
        db,
        allow_demo_data=settings.allow_demo_data,
        query_db=isinstance(request.app.state.db_engine, Engine),
    )
    for layer in layers:
        if layer.slug == slug:
            return ApiResponse(data=layer)
    raise AppError(
        status_code=404,
        title="Not Found",
        detail=f"Layer with slug '{slug}' was not found.",
        error_code="layer-not-found",
    )
