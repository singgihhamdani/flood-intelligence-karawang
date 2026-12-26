"""CSV & GeoJSON export endpoints with provenance metadata (FR-14)."""

from __future__ import annotations

import csv
import io
import json
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.audit.service import record_audit_log
from app.modules.auth.dependencies import require_internal_read_access
from app.modules.auth.service import AuthenticatedPrincipal

router = APIRouter(prefix="/exports", tags=["exports"])

_WIB = timezone(timedelta(hours=7))
_DISCLAIMER = (
    "Data pendukung keputusan (non-resmi untuk komponen prototype) - "
    "bukan peta resmi BPBD dan bukan sistem peringatan dini. "
    "Lihat Katalog Data untuk sumber, periode, dan keterbatasan."
)


def _now_wib() -> tuple[str, str]:
    now = datetime.now(_WIB)
    return now.isoformat(timespec="seconds"), now.strftime("%Y%m%d")


def _csv_response(
    filename: str,
    headers: list[str],
    rows: list[list[Any]],
) -> Response:
    buf = io.StringIO()
    buf.write("\ufeff")  # UTF-8 BOM for clean Excel compatibility on Windows
    writer = csv.writer(buf)
    writer.writerow(headers)
    for row in rows:
        writer.writerow(["" if val is None else val for val in row])
    return Response(
        content=buf.getvalue().encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _geojson_response(
    filename: str,
    metadata: dict[str, Any],
    features: list[dict[str, Any]],
) -> Response:
    payload = {
        "type": "FeatureCollection",
        "metadata": metadata,
        "features": features,
    }
    return Response(
        content=json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8"),
        media_type="application/geo+json; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{resource}")
def export_resource(
    resource: Literal["facilities", "flood-events", "hotspots"],
    request: Request,
    format: Literal["csv", "geojson"] = Query(default="csv"),
    verification_status: str | None = Query(default=None),
    facility_type: str | None = Query(default=None),
    land_context: str | None = Query(default=None),
    evidence_class: str | None = Query(default=None),
    within_region: bool = Query(default=False),
    q: str | None = Query(default=None, max_length=120),
    principal: AuthenticatedPrincipal | None = Depends(require_internal_read_access),
    db: Session = Depends(get_db),
) -> Response:
    """Export facilities, flood events, or inundation hotspots as CSV or GeoJSON with metadata."""
    region_code = request.app.state.region_config.code
    exported_at_wib, date_tag = _now_wib()
    filename = f"{region_code}-{resource}-{date_tag}.{format}"

    if resource == "facilities":
        filters = ["f.is_current = true"]
        params: dict[str, Any] = {}
        if facility_type:
            filters.append("f.facility_type = :facility_type")
            params["facility_type"] = facility_type
        if verification_status:
            filters.append("f.verification_status = :verification_status")
            params["verification_status"] = verification_status
        if within_region:
            filters.append("f.admin_area_id IS NOT NULL")
        if q and q.strip():
            filters.append(
                "(COALESCE(f.name, '') ILIKE :q OR COALESCE(a.name, '') ILIKE :q "
                "OR COALESCE(f.source_feature_id, '') ILIKE :q)"
            )
            params["q"] = f"%{q.strip()}%"
        where_sql = " AND ".join(filters)

        rows = (
            db.execute(
                text(
                    f"""
                    SELECT
                        f.id::text AS id,
                        f.name,
                        f.facility_type,
                        f.verification_status,
                        a.name AS admin_area_name,
                        (f.admin_area_id IS NOT NULL) AS in_admin_region,
                        f.source_feature_id,
                        f.attributes,
                        f.updated_at,
                        ST_X(f.geom) AS lon,
                        ST_Y(f.geom) AS lat,
                        ST_AsGeoJSON(f.geom, 6) AS geom_json
                    FROM public.critical_facilities f
                    LEFT JOIN public.administrative_areas a ON a.id = f.admin_area_id
                    WHERE {where_sql}
                    ORDER BY f.facility_type, f.name NULLS LAST
                    LIMIT 5000
                    """
                ),
                params,
            )
            .mappings()
            .all()
        )

        if principal is not None:
            record_audit_log(
                db,
                action="data.export",
                entity_type="critical_facility",
                actor_user_id=principal.id,
                request_id=getattr(request.state, "request_id", None),
                details={"resource": resource, "format": format, "row_count": len(rows)},
            )
            db.commit()

        if format == "geojson":
            features = [
                {
                    "type": "Feature",
                    "id": r["id"],
                    "properties": {
                        "id": r["id"],
                        "name": r["name"],
                        "facility_type": r["facility_type"],
                        "verification_status": r["verification_status"],
                        "admin_area_name": r["admin_area_name"],
                        "in_admin_region": bool(r["in_admin_region"]),
                        "source_feature_id": r["source_feature_id"],
                        "verified_by": (r["attributes"] or {}).get("verified_by"),
                        "verified_at": (r["attributes"] or {}).get("verified_at"),
                        "verification_note": (r["attributes"] or {}).get("verification_note"),
                        "manual_override": bool((r["attributes"] or {}).get("manual_override")),
                    },
                    "geometry": json.loads(r["geom_json"]),
                }
                for r in rows
            ]
            return _geojson_response(
                filename,
                {
                    "resource": resource,
                    "region": region_code,
                    "exported_at_wib": exported_at_wib,
                    "feature_count": len(features),
                    "disclaimer": _DISCLAIMER,
                },
                features,
            )

        return _csv_response(
            filename,
            [
                "id",
                "name",
                "facility_type",
                "verification_status",
                "admin_area_name",
                "in_admin_region",
                "source_feature_id",
                "lon",
                "lat",
                "verified_by",
                "verified_at",
                "verification_note",
                "manual_override",
                "exported_at_wib",
                "disclaimer",
            ],
            [
                [
                    r["id"],
                    r["name"],
                    r["facility_type"],
                    r["verification_status"],
                    r["admin_area_name"],
                    r["in_admin_region"],
                    r["source_feature_id"],
                    round(float(r["lon"]), 6) if r["lon"] is not None else None,
                    round(float(r["lat"]), 6) if r["lat"] is not None else None,
                    (r["attributes"] or {}).get("verified_by"),
                    (r["attributes"] or {}).get("verified_at"),
                    (r["attributes"] or {}).get("verification_note"),
                    bool((r["attributes"] or {}).get("manual_override")),
                    exported_at_wib,
                    _DISCLAIMER,
                ]
                for r in rows
            ],
        )

    if resource == "flood-events":
        clauses = ["r.code = :region_code", "fe.is_demo = false"]
        params = {"region_code": region_code}
        if verification_status:
            clauses.append("fe.verification_status = :verification_status")
            params["verification_status"] = verification_status
        if q and q.strip():
            clauses.append(
                "(fe.title ILIKE :q OR COALESCE(fe.location_description, '') ILIKE :q "
                "OR fe.source_reference ILIKE :q)"
            )
            params["q"] = f"%{q.strip()}%"
        where_sql = " AND ".join(clauses)

        rows = (
            db.execute(
                text(
                    f"""
                    SELECT
                        fe.id::text AS id,
                        fe.title,
                        fe.event_start,
                        fe.time_precision,
                        fe.location_precision,
                        fe.location_description,
                        fe.source_type,
                        fe.source_reference,
                        fe.reported_depth_cm,
                        fe.verification_status,
                        COALESCE(u.full_name, u.email) AS verified_by_name,
                        fe.verified_at,
                        fe.verification_note,
                        ST_X(ST_PointOnSurface(fe.geom)) AS lon,
                        ST_Y(ST_PointOnSurface(fe.geom)) AS lat,
                        ST_AsGeoJSON(ST_PointOnSurface(fe.geom), 6) AS geom_json
                    FROM public.flood_events fe
                    JOIN public.regions r ON r.id = fe.region_id
                    LEFT JOIN public.users u ON u.id = fe.verified_by
                    WHERE {where_sql}
                    ORDER BY fe.event_start DESC
                    LIMIT 5000
                    """
                ),
                params,
            )
            .mappings()
            .all()
        )

        if principal is not None:
            record_audit_log(
                db,
                action="data.export",
                entity_type="flood_event",
                actor_user_id=principal.id,
                request_id=getattr(request.state, "request_id", None),
                details={"resource": resource, "format": format, "row_count": len(rows)},
            )
            db.commit()

        if format == "geojson":
            features = [
                {
                    "type": "Feature",
                    "id": r["id"],
                    "properties": {
                        "id": r["id"],
                        "title": r["title"],
                        "event_start": r["event_start"].isoformat(),
                        "time_precision": r["time_precision"],
                        "location_precision": r["location_precision"],
                        "location_description": r["location_description"],
                        "source_type": r["source_type"],
                        "source_reference": r["source_reference"],
                        "reported_depth_cm": r["reported_depth_cm"],
                        "verification_status": r["verification_status"],
                        "verified_by_name": r["verified_by_name"],
                        "verified_at": r["verified_at"].isoformat() if r["verified_at"] else None,
                        "verification_note": r["verification_note"],
                    },
                    "geometry": json.loads(r["geom_json"]),
                }
                for r in rows
            ]
            return _geojson_response(
                filename,
                {
                    "resource": resource,
                    "region": region_code,
                    "exported_at_wib": exported_at_wib,
                    "feature_count": len(features),
                    "disclaimer": _DISCLAIMER,
                },
                features,
            )

        return _csv_response(
            filename,
            [
                "id",
                "title",
                "event_start",
                "time_precision",
                "location_precision",
                "location_description",
                "source_type",
                "source_reference",
                "reported_depth_cm",
                "verification_status",
                "verified_by_name",
                "verified_at",
                "verification_note",
                "lon",
                "lat",
                "exported_at_wib",
                "disclaimer",
            ],
            [
                [
                    r["id"],
                    r["title"],
                    r["event_start"].isoformat(),
                    r["time_precision"],
                    r["location_precision"],
                    r["location_description"],
                    r["source_type"],
                    r["source_reference"],
                    r["reported_depth_cm"],
                    r["verification_status"],
                    r["verified_by_name"],
                    r["verified_at"].isoformat() if r["verified_at"] else None,
                    r["verification_note"],
                    round(float(r["lon"]), 6) if r["lon"] is not None else None,
                    round(float(r["lat"]), 6) if r["lat"] is not None else None,
                    exported_at_wib,
                    _DISCLAIMER,
                ]
                for r in rows
            ],
        )

    # resource == "hotspots"
    clauses = ["r.code = :region_code", "h.is_current = true", "h.review_status != 'rejected'"]
    params = {"region_code": region_code}
    if land_context == "settlement_and_mixed":
        clauses.append("h.land_context IN ('settlement', 'mixed')")
    elif land_context and land_context != "all":
        clauses.append("h.land_context = :land_context")
        params["land_context"] = land_context
    if evidence_class:
        clauses.append("h.evidence_class = :evidence_class")
        params["evidence_class"] = evidence_class
    where_sql = " AND ".join(clauses)

    rows = (
        db.execute(
            text(
                f"""
                SELECT
                    h.id::text AS id,
                    h.hotspot_code,
                    h.evidence_class,
                    h.review_status,
                    h.land_context,
                    h.area_m2,
                    h.observation_count,
                    h.detection_count,
                    h.frequency_ratio,
                    h.reported_event_count,
                    h.explanation,
                    ST_X(ST_Centroid(h.geom)) AS lon,
                    ST_Y(ST_Centroid(h.geom)) AS lat,
                    ST_AsGeoJSON(h.geom, 6) AS geom_json
                FROM public.inundation_hotspots h
                JOIN public.regions r ON r.id = h.region_id
                WHERE {where_sql}
                ORDER BY h.area_m2 DESC
                LIMIT 5000
                """
            ),
            params,
        )
        .mappings()
        .all()
    )

    if principal is not None:
        record_audit_log(
            db,
            action="data.export",
            entity_type="inundation_hotspot",
            actor_user_id=principal.id,
            request_id=getattr(request.state, "request_id", None),
            details={"resource": resource, "format": format, "row_count": len(rows)},
        )
        db.commit()

    if format == "geojson":
        features = [
            {
                "type": "Feature",
                "id": r["id"],
                "properties": {
                    "id": r["id"],
                    "hotspot_code": r["hotspot_code"],
                    "evidence_class": r["evidence_class"],
                    "review_status": r["review_status"],
                    "land_context": r["land_context"],
                    "area_ha": round(float(r["area_m2"]) / 10000.0, 2),
                    "observation_count": r["observation_count"],
                    "detection_count": r["detection_count"],
                    "frequency_ratio": (
                        round(float(r["frequency_ratio"]), 4)
                        if r["frequency_ratio"] is not None
                        else None
                    ),
                    "reported_event_count": r["reported_event_count"],
                    "explanation": r["explanation"],
                },
                "geometry": json.loads(r["geom_json"]),
            }
            for r in rows
        ]
        return _geojson_response(
            filename,
            {
                "resource": resource,
                "region": region_code,
                "exported_at_wib": exported_at_wib,
                "feature_count": len(features),
                "disclaimer": _DISCLAIMER,
            },
            features,
        )

    return _csv_response(
        filename,
        [
            "id",
            "hotspot_code",
            "evidence_class",
            "review_status",
            "land_context",
            "area_ha",
            "observation_count",
            "detection_count",
            "frequency_ratio",
            "reported_event_count",
            "lon",
            "lat",
            "explanation",
            "exported_at_wib",
            "disclaimer",
        ],
        [
            [
                r["id"],
                r["hotspot_code"],
                r["evidence_class"],
                r["review_status"],
                r["land_context"],
                round(float(r["area_m2"]) / 10000.0, 2),
                r["observation_count"],
                r["detection_count"],
                (
                    round(float(r["frequency_ratio"]), 4)
                    if r["frequency_ratio"] is not None
                    else None
                ),
                r["reported_event_count"],
                round(float(r["lon"]), 6) if r["lon"] is not None else None,
                round(float(r["lat"]), 6) if r["lat"] is not None else None,
                r["explanation"],
                exported_at_wib,
                _DISCLAIMER,
            ]
            for r in rows
        ],
    )
