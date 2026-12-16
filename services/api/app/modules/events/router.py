"""Router for GET/POST /api/v1/flood-events (PD-13 + manual analyst entry)."""

from __future__ import annotations

import json
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import AppError
from app.core.responses import ApiResponse, PaginatedResponse, PaginationMeta
from app.modules.auth.dependencies import (
    require_csrf,
    require_internal_read_access,
    require_permission,
)
from app.modules.auth.permissions import Permission
from app.modules.auth.service import AuthenticatedPrincipal
from app.modules.events.schemas import (
    FloodEventCreateIn,
    FloodEventCreateResultOut,
    FloodEventOut,
)
from app.modules.events.service import create_flood_event

router = APIRouter(prefix="/flood-events", tags=["flood-events"])


@router.get("", response_model=None)
def list_flood_events(
    request: Request,
    verification_status: str | None = Query(default=None),
    location_precision: str | None = Query(default=None),
    admin_area_id: UUID | None = Query(default=None),
    format: Literal["json", "geojson"] = Query(default="json"),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _principal: AuthenticatedPrincipal | None = Depends(require_internal_read_access),
    db: Session = Depends(get_db),
) -> PaginatedResponse[FloodEventOut] | dict[str, Any]:
    """List recorded historical/manual flood events (honest location precision metadata)."""
    region_code = request.app.state.region_config.code
    clauses = ["r.code = :region_code", "fe.is_demo = false"]
    params: dict[str, Any] = {"region_code": region_code, "limit": limit, "offset": offset}

    if verification_status:
        clauses.append("fe.verification_status = :verification_status")
        params["verification_status"] = verification_status
    if location_precision:
        clauses.append("fe.location_precision = :location_precision")
        params["location_precision"] = location_precision
    if admin_area_id is not None:
        clauses.append(
            "EXISTS (SELECT 1 FROM public.flood_event_areas fea "
            "WHERE fea.flood_event_id = fe.id AND fea.admin_area_id = :admin_area_id)"
        )
        params["admin_area_id"] = str(admin_area_id)

    where_sql = " AND ".join(clauses)

    total = int(
        db.execute(
            text(
                f"SELECT COUNT(*) FROM public.flood_events fe "
                f"JOIN public.regions r ON r.id = fe.region_id WHERE {where_sql}"
            ),
            params,
        ).scalar_one()
    )

    rows = (
        db.execute(
            text(
                f"""
                SELECT
                    fe.id,
                    fe.title,
                    fe.event_start,
                    fe.event_end,
                    fe.time_precision,
                    fe.location_precision,
                    fe.location_description,
                    fe.description,
                    fe.source_type,
                    fe.source_reference,
                    fe.source_url,
                    fe.reported_depth_cm,
                    fe.reported_impacts,
                    fe.verification_status,
                    fe.data_origin,
                    fe.created_at,
                    ST_X(ST_PointOnSurface(fe.geom)) AS cx,
                    ST_Y(ST_PointOnSurface(fe.geom)) AS cy,
                    ST_AsGeoJSON(ST_PointOnSurface(fe.geom), 6) AS pt_json,
                    COALESCE(
                        (
                            SELECT ARRAY_AGG(a.name ORDER BY a.level DESC, a.name ASC)
                            FROM public.flood_event_areas fea
                            JOIN public.administrative_areas a ON a.id = fea.admin_area_id
                            WHERE fea.flood_event_id = fe.id
                              AND a.level IN ('village', 'district', 'regency')
                        ),
                        ARRAY[]::text[]
                    ) AS area_names,
                    (
                        SELECT COUNT(*)::int
                        FROM public.inundation_hotspot_evidence he
                        WHERE he.flood_event_id = fe.id
                    ) AS linked_hotspot_count
                FROM public.flood_events fe
                JOIN public.regions r ON r.id = fe.region_id
                WHERE {where_sql}
                ORDER BY fe.event_start DESC, fe.created_at DESC
                LIMIT :limit OFFSET :offset
                """
            ),
            params,
        )
        .mappings()
        .all()
    )

    if format == "geojson":
        features = [
            {
                "type": "Feature",
                "id": str(row["id"]),
                "properties": {
                    "id": str(row["id"]),
                    "title": row["title"],
                    "event_start": row["event_start"].isoformat(),
                    "location_precision": row["location_precision"],
                    "source_type": row["source_type"],
                    "source_reference": row["source_reference"],
                    "reported_depth_cm": row["reported_depth_cm"],
                    "verification_status": row["verification_status"],
                    "linked_hotspot_count": int(row["linked_hotspot_count"]),
                    "areas": ", ".join(list(row["area_names"])[:4]),
                },
                "geometry": json.loads(row["pt_json"]),
            }
            for row in rows
        ]
        return {"type": "FeatureCollection", "features": features}

    items = [
        FloodEventOut(
            id=str(row["id"]),
            title=str(row["title"]),
            event_start=row["event_start"].isoformat(),
            event_end=row["event_end"].isoformat() if row["event_end"] else None,
            time_precision=str(row["time_precision"]),
            location_precision=str(row["location_precision"]),
            location_description=row["location_description"],
            description=row["description"],
            source_type=str(row["source_type"]),
            source_reference=str(row["source_reference"]),
            source_url=row["source_url"],
            reported_depth_cm=(
                float(row["reported_depth_cm"]) if row["reported_depth_cm"] is not None else None
            ),
            reported_impacts=dict(row["reported_impacts"] or {}),
            verification_status=str(row["verification_status"]),
            data_origin=str(row["data_origin"]),
            centroid=[round(float(row["cx"]), 6), round(float(row["cy"]), 6)],
            area_names=list(row["area_names"] or []),
            linked_hotspot_count=int(row["linked_hotspot_count"]),
            created_at=row["created_at"].isoformat(),
        )
        for row in rows
    ]
    return PaginatedResponse(
        data=items,
        meta=PaginationMeta(total=total, limit=limit, offset=offset),
    )


@router.post("", response_model=ApiResponse[FloodEventCreateResultOut], status_code=201)
def create_flood_event_endpoint(
    payload: FloodEventCreateIn,
    request: Request,
    _csrf: None = Depends(require_csrf),
    principal: AuthenticatedPrincipal = Depends(require_permission(Permission.MANAGE_EVENTS)),
    db: Session = Depends(get_db),
) -> ApiResponse[FloodEventCreateResultOut]:
    """Record a manual flood event (analyst/operator/admin) with precision-guarded E2 linking."""
    region_code = request.app.state.region_config.code
    if payload.event_end is not None and payload.event_end < payload.event_start:
        raise AppError(
            status_code=422,
            title="Validation Error",
            detail="Waktu selesai kejadian (event_end) tidak boleh lebih awal dari event_start.",
            error_code="invalid-event-dates",
        )

    try:
        event, summary = create_flood_event(
            db,
            region_code=region_code,
            title=payload.title,
            event_start=payload.event_start,
            event_end=payload.event_end,
            time_precision=payload.time_precision,
            location_precision=payload.location_precision,
            lon=payload.lon,
            lat=payload.lat,
            geojson_geometry=None,
            admin_area_id=payload.admin_area_id,
            location_description=payload.location_description,
            description=payload.description,
            source_type=payload.source_type,
            source_reference=payload.source_reference,
            source_url=payload.source_url,
            reported_depth_cm=payload.reported_depth_cm,
            reported_impacts=payload.reported_impacts,
            verification_status=payload.verification_status,
            actor_user_id=principal.id,
            request_id=getattr(request.state, "request_id", None),
        )
        db.commit()
    except ValueError as exc:
        db.rollback()
        raise AppError(
            status_code=422,
            title="Validation Error",
            detail=str(exc),
            error_code="invalid-flood-event",
        ) from exc

    pt_row = (
        db.execute(
            text(
                "SELECT ST_X(ST_PointOnSurface(geom)) AS cx, ST_Y(ST_PointOnSurface(geom)) AS cy "
                "FROM public.flood_events WHERE id = :eid"
            ),
            {"eid": str(event.id)},
        )
        .mappings()
        .one()
    )
    area_rows: list[Any] = list(
        db.execute(
            text(
                """
                SELECT a.name
                FROM public.flood_event_areas fea
                JOIN public.administrative_areas a ON a.id = fea.admin_area_id
                WHERE fea.flood_event_id = :eid
                ORDER BY a.level DESC, a.name ASC
                """
            ),
            {"eid": str(event.id)},
        )
        .scalars()
        .all()
    )

    event_out = FloodEventOut(
        id=str(event.id),
        title=event.title,
        event_start=event.event_start.isoformat(),
        event_end=event.event_end.isoformat() if event.event_end else None,
        time_precision=event.time_precision,
        location_precision=event.location_precision,
        location_description=event.location_description,
        description=event.description,
        source_type=event.source_type,
        source_reference=event.source_reference,
        source_url=event.source_url,
        reported_depth_cm=event.reported_depth_cm,
        reported_impacts=dict(event.reported_impacts or {}),
        verification_status=event.verification_status,
        data_origin=event.data_origin,
        centroid=[round(float(pt_row["cx"]), 6), round(float(pt_row["cy"]), 6)],
        area_names=[str(n) for n in area_rows],
        linked_hotspot_count=len(summary.linked_hotspot_ids),
        created_at=event.created_at.isoformat(),
    )

    return ApiResponse(
        data=FloodEventCreateResultOut(
            event=event_out,
            linked_area_count=summary.linked_area_count,
            linked_hotspot_ids=[str(hid) for hid in summary.linked_hotspot_ids],
            promoted_hotspot_ids=[str(hid) for hid in summary.promoted_hotspot_ids],
            link_policy_note=summary.link_policy_note,
        )
    )
