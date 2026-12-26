"""Router for /api/v1/flood-events (list, GeoJSON, detail, create, update, verify, delete)."""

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
from app.modules.events.models import FloodEvent
from app.modules.events.schemas import (
    FloodEventCreateIn,
    FloodEventCreateResultOut,
    FloodEventDeleteOut,
    FloodEventOut,
    FloodEventUpdateIn,
    FloodEventVerifyIn,
    FloodReplayMonthOut,
    FloodReplayTimelineOut,
)
from app.modules.events.service import (
    create_flood_event,
    delete_flood_event,
    update_flood_event,
    verify_flood_event,
)

router = APIRouter(prefix="/flood-events", tags=["flood-events"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client is not None else None


_EVENT_SELECT_SQL = """
    SELECT
        fe.id,
        fe.title,
        fe.event_start,
        to_char(fe.event_start AT TIME ZONE 'Asia/Jakarta', 'YYYY-MM') AS event_month,
        fe.event_end,
        fe.time_precision,
        fe.location_precision,
        fe.location_description,
        fe.description,
        fe.source_type,
        fe.source_reference,
        fe.source_url,
        fe.reported_at,
        fe.reported_depth_cm,
        fe.reported_impacts,
        fe.verification_status,
        COALESCE(u.full_name, u.email) AS verified_by_name,
        fe.verified_at,
        fe.verification_note,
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
    LEFT JOIN public.users u ON u.id = fe.verified_by
"""


def _row_to_event_out(row: Any) -> FloodEventOut:
    return FloodEventOut(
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
        verified_by_name=row["verified_by_name"],
        verified_at=row["verified_at"].isoformat() if row["verified_at"] else None,
        verification_note=row["verification_note"],
        data_origin=str(row["data_origin"]),
        centroid=[round(float(row["cx"]), 6), round(float(row["cy"]), 6)],
        area_names=list(row["area_names"] or []),
        linked_hotspot_count=int(row["linked_hotspot_count"]),
        created_at=row["created_at"].isoformat(),
    )


def _fetch_event_row(db: Session, event_id: UUID) -> Any | None:
    return (
        db.execute(
            text(f"{_EVENT_SELECT_SQL} WHERE fe.id = :eid AND fe.is_demo = false"),
            {"eid": str(event_id)},
        )
        .mappings()
        .first()
    )


@router.get("", response_model=None)
def list_flood_events(
    request: Request,
    verification_status: str | None = Query(default=None),
    location_precision: str | None = Query(default=None),
    admin_area_id: UUID | None = Query(default=None),
    q: str | None = Query(default=None, max_length=120),
    format: Literal["json", "geojson"] = Query(default="json"),
    limit: int | None = Query(default=None, ge=1, le=5000),
    offset: int = Query(default=0, ge=0),
    _principal: AuthenticatedPrincipal | None = Depends(require_internal_read_access),
    db: Session = Depends(get_db),
) -> PaginatedResponse[FloodEventOut] | dict[str, Any]:
    """List recorded historical/manual flood events (honest location precision metadata)."""
    effective_limit = limit if limit is not None else (2000 if format == "geojson" else 50)
    region_code = request.app.state.region_config.code
    clauses = ["r.code = :region_code", "fe.is_demo = false"]
    params: dict[str, Any] = {
        "region_code": region_code,
        "limit": effective_limit,
        "offset": offset,
    }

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
    if q and q.strip():
        clauses.append(
            "("
            "fe.title ILIKE :q OR "
            "COALESCE(fe.location_description, '') ILIKE :q OR "
            "fe.source_reference ILIKE :q OR "
            "EXISTS ("
            "  SELECT 1 FROM public.flood_event_areas fea "
            "  JOIN public.administrative_areas a ON a.id = fea.admin_area_id "
            "  WHERE fea.flood_event_id = fe.id AND a.name ILIKE :q"
            ")"
            ")"
        )
        params["q"] = f"%{q.strip()}%"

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
                {_EVENT_SELECT_SQL}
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
                    "event_month": str(row["event_month"]),
                    "time_precision": str(row["time_precision"]),
                    "reported_at": row["reported_at"].isoformat() if row["reported_at"] else None,
                    "location_precision": row["location_precision"],
                    "location_description": row["location_description"],
                    "description": row["description"],
                    "source_type": row["source_type"],
                    "source_reference": row["source_reference"],
                    "reported_depth_cm": row["reported_depth_cm"],
                    "verification_status": row["verification_status"],
                    "verified_by_name": row["verified_by_name"],
                    "verified_at": row["verified_at"].isoformat() if row["verified_at"] else None,
                    "verification_note": row["verification_note"],
                    "lon": round(float(row["cx"]), 6),
                    "lat": round(float(row["cy"]), 6),
                    "linked_hotspot_count": int(row["linked_hotspot_count"]),
                    "areas": ", ".join(list(row["area_names"])[:4]),
                },
                "geometry": json.loads(row["pt_json"]),
            }
            for row in rows
        ]
        return {"type": "FeatureCollection", "features": features}

    return PaginatedResponse(
        data=[_row_to_event_out(row) for row in rows],
        meta=PaginationMeta(total=total, limit=effective_limit, offset=offset),
    )


@router.get("/replay-timeline", response_model=ApiResponse[FloodReplayTimelineOut])
def get_flood_replay_timeline(
    request: Request,
    verification_status: str | None = Query(default=None),
    _principal: AuthenticatedPrincipal | None = Depends(require_internal_read_access),
    db: Session = Depends(get_db),
) -> ApiResponse[FloodReplayTimelineOut]:
    """Chronological monthly flood replay frames paired with CHIRPS rainfall (FR-17 Tier B)."""
    region_code = request.app.state.region_config.code
    clauses = ["r.code = :region_code", "fe.is_demo = false"]
    params: dict[str, Any] = {"region_code": region_code}
    if verification_status:
        clauses.append("fe.verification_status = :verification_status")
        params["verification_status"] = verification_status
    where_sql = " AND ".join(clauses)

    month_rows = (
        db.execute(
            text(
                f"""
                WITH base AS (
                    SELECT
                        fe.id,
                        to_char(fe.event_start AT TIME ZONE 'Asia/Jakarta', 'YYYY-MM') AS ym,
                        fe.verification_status,
                        fe.location_precision,
                        fe.reported_depth_cm,
                        ST_PointOnSurface(fe.geom) AS pt
                    FROM public.flood_events fe
                    JOIN public.regions r ON r.id = fe.region_id
                    WHERE {where_sql}
                ),
                area_counts AS (
                    SELECT
                        b.ym,
                        a.name,
                        a.level,
                        COUNT(DISTINCT b.id) AS cnt
                    FROM base b
                    JOIN public.flood_event_areas fea ON fea.flood_event_id = b.id
                    JOIN public.administrative_areas a ON a.id = fea.admin_area_id
                    WHERE a.level IN ('village', 'district')
                    GROUP BY b.ym, a.name, a.level
                ),
                top_areas AS (
                    SELECT
                        ym,
                        ARRAY(
                            SELECT ac2.name
                            FROM area_counts ac2
                            WHERE ac2.ym = ac.ym
                            ORDER BY
                                CASE WHEN ac2.level = 'village' THEN 0 ELSE 1 END,
                                ac2.cnt DESC,
                                ac2.name ASC
                            LIMIT 4
                        ) AS names,
                        COUNT(
                            DISTINCT CASE WHEN level = 'village' THEN name END
                        )::int AS village_cnt
                    FROM area_counts ac
                    GROUP BY ym
                )
                SELECT
                    b.ym,
                    COUNT(*)::int AS event_count,
                    COUNT(*) FILTER (WHERE b.verification_status = 'verified')::int
                        AS verified_count,
                    COUNT(*) FILTER (
                        WHERE b.location_precision IN ('exact', 'street', 'approximate')
                    )::int AS precise_count,
                    COALESCE(ta.village_cnt, 0)::int AS affected_villages_count,
                    COALESCE(ta.names, ARRAY[]::text[]) AS top_areas,
                    MAX(b.reported_depth_cm) AS max_depth_cm,
                    AVG(b.reported_depth_cm) AS avg_depth_cm,
                    ST_XMin(ST_Extent(b.pt)) AS min_lon,
                    ST_YMin(ST_Extent(b.pt)) AS min_lat,
                    ST_XMax(ST_Extent(b.pt)) AS max_lon,
                    ST_YMax(ST_Extent(b.pt)) AS max_lat
                FROM base b
                LEFT JOIN top_areas ta ON ta.ym = b.ym
                GROUP BY b.ym, ta.village_cnt, ta.names
                ORDER BY b.ym ASC
                """
            ),
            params,
        )
        .mappings()
        .all()
    )

    rain_bounds = (
        db.execute(
            text(
                """
                SELECT
                    MIN(ro.period_start)::date AS min_date,
                    MAX(ro.period_start)::date AS max_date
                FROM public.rainfall_observations ro
                JOIN public.administrative_areas a ON a.id = ro.admin_area_id
                JOIN public.regions r ON r.id = a.region_id
                WHERE r.code = :region_code
                  AND ro.aggregation = 'daily'
                  AND ro.statistic = 'mean'
                """
            ),
            {"region_code": region_code},
        )
        .mappings()
        .first()
    )

    rain_rows = (
        db.execute(
            text(
                """
                WITH daily_region AS (
                    SELECT
                        to_char(ro.period_start AT TIME ZONE 'UTC', 'YYYY-MM') AS ym,
                        (ro.period_start AT TIME ZONE 'UTC')::date AS day_utc,
                        AVG(ro.value_mm) AS mean_mm
                    FROM public.rainfall_observations ro
                    JOIN public.administrative_areas a ON a.id = ro.admin_area_id
                    JOIN public.regions r ON r.id = a.region_id
                    WHERE r.code = :region_code
                      AND ro.aggregation = 'daily'
                      AND ro.statistic = 'mean'
                      AND a.level = 'district'
                    GROUP BY 1, 2
                )
                SELECT
                    ym,
                    COUNT(*)::int AS rain_days,
                    SUM(mean_mm) AS total_mm,
                    MAX(mean_mm) AS max_daily_mm
                FROM daily_region
                GROUP BY ym
                """
            ),
            {"region_code": region_code},
        )
        .mappings()
        .all()
    )
    rain_by_ym = {str(r["ym"]): r for r in rain_rows}

    frames: list[FloodReplayMonthOut] = []
    total_events = 0
    verified_events = 0

    for row in month_rows:
        ym = str(row["ym"])
        ev_cnt = int(row["event_count"])
        ver_cnt = int(row["verified_count"])
        total_events += ev_cnt
        verified_events += ver_cnt

        bbox: list[float] | None = None
        if all(row[k] is not None for k in ("min_lon", "min_lat", "max_lon", "max_lat")):
            bbox = [
                round(float(row["min_lon"]), 6),
                round(float(row["min_lat"]), 6),
                round(float(row["max_lon"]), 6),
                round(float(row["max_lat"]), 6),
            ]

        rain_rec = rain_by_ym.get(ym)
        rain_days = int(rain_rec["rain_days"]) if rain_rec else 0
        rain_total = (
            round(float(rain_rec["total_mm"]), 1)
            if rain_rec and rain_days >= 10 and rain_rec["total_mm"] is not None
            else None
        )
        rain_max = (
            round(float(rain_rec["max_daily_mm"]), 1)
            if rain_rec and rain_days >= 10 and rain_rec["max_daily_mm"] is not None
            else None
        )

        frames.append(
            FloodReplayMonthOut(
                month=ym,
                event_count=ev_cnt,
                verified_count=ver_cnt,
                precise_count=int(row["precise_count"]),
                affected_villages_count=int(row["affected_villages_count"]),
                top_areas=list(row["top_areas"] or []),
                max_depth_cm=(
                    round(float(row["max_depth_cm"]), 1)
                    if row["max_depth_cm"] is not None
                    else None
                ),
                avg_depth_cm=(
                    round(float(row["avg_depth_cm"]), 1)
                    if row["avg_depth_cm"] is not None
                    else None
                ),
                bbox=bbox,
                rainfall_total_mm=rain_total,
                rainfall_max_daily_mm=rain_max,
                rainfall_days=rain_days,
            )
        )

    min_rain = (
        rain_bounds["min_date"].isoformat()
        if rain_bounds and rain_bounds["min_date"] is not None
        else None
    )
    max_rain = (
        rain_bounds["max_date"].isoformat()
        if rain_bounds and rain_bounds["max_date"] is not None
        else None
    )

    return ApiResponse(
        data=FloodReplayTimelineOut(
            region_code=region_code,
            total_events=total_events,
            verified_events=verified_events,
            rainfall_min_date=min_rain,
            rainfall_max_date=max_rain,
            rainfall_source_note=(
                "CHIRPS V3 Daily SAT (rata-rata 30 kecamatan, UTC; estimasi satelit)"
            ),
            frames=frames,
        )
    )


@router.get("/{event_id}", response_model=ApiResponse[FloodEventOut])
def get_flood_event(
    event_id: UUID,
    _principal: AuthenticatedPrincipal | None = Depends(require_internal_read_access),
    db: Session = Depends(get_db),
) -> ApiResponse[FloodEventOut]:
    """Retrieve a single flood event by ID."""
    row = _fetch_event_row(db, event_id)
    if row is None:
        raise AppError(
            status_code=404,
            title="Not Found",
            detail="Kejadian banjir tidak ditemukan.",
            error_code="flood-event-not-found",
        )
    return ApiResponse(data=_row_to_event_out(row))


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

    row = _fetch_event_row(db, event.id)
    assert row is not None
    return ApiResponse(
        data=FloodEventCreateResultOut(
            event=_row_to_event_out(row),
            linked_area_count=summary.linked_area_count,
            linked_hotspot_ids=[str(hid) for hid in summary.linked_hotspot_ids],
            promoted_hotspot_ids=[str(hid) for hid in summary.promoted_hotspot_ids],
            link_policy_note=summary.link_policy_note,
        )
    )


@router.patch("/{event_id}", response_model=ApiResponse[FloodEventOut])
def update_flood_event_endpoint(
    event_id: UUID,
    payload: FloodEventUpdateIn,
    request: Request,
    _csrf: None = Depends(require_csrf),
    principal: AuthenticatedPrincipal = Depends(require_permission(Permission.MANAGE_EVENTS)),
    db: Session = Depends(get_db),
) -> ApiResponse[FloodEventOut]:
    """Update a flood event, re-link hotspots/areas, and log audit entry."""
    event = db.get(FloodEvent, event_id)
    if event is None or event.is_demo:
        raise AppError(
            status_code=404,
            title="Not Found",
            detail="Kejadian banjir tidak ditemukan.",
            error_code="flood-event-not-found",
        )

    try:
        update_flood_event(
            db,
            event,
            title=payload.title,
            event_start=payload.event_start,
            event_end=payload.event_end,
            time_precision=payload.time_precision,
            location_precision=payload.location_precision,
            lon=payload.lon,
            lat=payload.lat,
            location_description=payload.location_description,
            description=payload.description,
            source_type=payload.source_type,
            source_reference=payload.source_reference,
            source_url=payload.source_url,
            reported_depth_cm=payload.reported_depth_cm,
            verification_status=payload.verification_status,
            verification_note=payload.verification_note,
            actor_user_id=principal.id,
            request_id=getattr(request.state, "request_id", None),
            ip_address=_client_ip(request),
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

    row = _fetch_event_row(db, event.id)
    assert row is not None
    return ApiResponse(data=_row_to_event_out(row))


@router.post("/{event_id}/verify", response_model=ApiResponse[FloodEventOut])
def verify_flood_event_endpoint(
    event_id: UUID,
    payload: FloodEventVerifyIn,
    request: Request,
    _csrf: None = Depends(require_csrf),
    principal: AuthenticatedPrincipal = Depends(require_permission(Permission.MANAGE_EVENTS)),
    db: Session = Depends(get_db),
) -> ApiResponse[FloodEventOut]:
    """Quickly verify, mark under review, or reject a flood event with hotspot E2 recomputation."""
    event = db.get(FloodEvent, event_id)
    if event is None or event.is_demo:
        raise AppError(
            status_code=404,
            title="Not Found",
            detail="Kejadian banjir tidak ditemukan.",
            error_code="flood-event-not-found",
        )

    verify_flood_event(
        db,
        event,
        verification_status=payload.verification_status,
        verification_note=payload.verification_note,
        actor_user_id=principal.id,
        request_id=getattr(request.state, "request_id", None),
        ip_address=_client_ip(request),
    )
    db.commit()

    row = _fetch_event_row(db, event.id)
    assert row is not None
    return ApiResponse(data=_row_to_event_out(row))


@router.delete("/{event_id}", response_model=ApiResponse[FloodEventDeleteOut])
def delete_flood_event_endpoint(
    event_id: UUID,
    request: Request,
    reason: str | None = Query(default=None, max_length=500),
    _csrf: None = Depends(require_csrf),
    principal: AuthenticatedPrincipal = Depends(require_permission(Permission.MANAGE_EVENTS)),
    db: Session = Depends(get_db),
) -> ApiResponse[FloodEventDeleteOut]:
    """Delete a flood event and recompute affected hotspots."""
    event = db.get(FloodEvent, event_id)
    if event is None or event.is_demo:
        raise AppError(
            status_code=404,
            title="Not Found",
            detail="Kejadian banjir tidak ditemukan.",
            error_code="flood-event-not-found",
        )

    recomputed = delete_flood_event(
        db,
        event,
        reason=reason,
        actor_user_id=principal.id,
        request_id=getattr(request.state, "request_id", None),
        ip_address=_client_ip(request),
    )
    db.commit()

    return ApiResponse(
        data=FloodEventDeleteOut(
            id=str(event_id),
            deleted=True,
            recomputed_hotspot_count=recomputed,
        )
    )
