"""Endpoints for GET /api/v1/rivers and GET /api/v1/facilities."""

from __future__ import annotations

import json
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import AppError
from app.core.responses import PaginatedResponse, PaginationMeta
from app.modules.auth.dependencies import require_internal_read_access
from app.modules.auth.service import AuthenticatedPrincipal

router = APIRouter(tags=["reference"])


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


def _parse_bbox(raw_bbox: str | None) -> tuple[float, float, float, float] | None:
    if not raw_bbox:
        return None
    parts = [p.strip() for p in raw_bbox.split(",")]
    if len(parts) != 4:
        raise AppError(
            status_code=422,
            title="Validation Error",
            detail="Parameter bbox harus berformat minLon,minLat,maxLon,maxLat.",
            error_code="invalid-bbox",
        )
    try:
        vals = tuple(float(p) for p in parts)
    except ValueError as exc:
        raise AppError(
            status_code=422,
            title="Validation Error",
            detail="Nilai koordinat bbox harus berupa angka.",
            error_code="invalid-bbox",
        ) from exc
    if vals[0] >= vals[2] or vals[1] >= vals[3]:
        raise AppError(
            status_code=422,
            title="Validation Error",
            detail="Koordinat min bbox harus lebih kecil dari koordinat max.",
            error_code="invalid-bbox",
        )
    return (vals[0], vals[1], vals[2], vals[3])


@router.get("/rivers")
def list_rivers(
    river_class: str | None = Query(default=None),
    bbox: str | None = Query(default=None),
    format: Literal["json", "geojson"] = Query(default="json"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _principal: AuthenticatedPrincipal | None = Depends(require_internal_read_access),
    db: Session = Depends(get_db),
) -> Any:
    """List OSM rivers & canals as paginated JSON or simplified EPSG:4326 GeoJSON."""
    filters = ["r.is_current = true"]
    params: dict[str, Any] = {}
    if river_class:
        filters.append("r.river_class = :river_class")
        params["river_class"] = river_class
    parsed_bbox = _parse_bbox(bbox)
    if parsed_bbox is not None:
        filters.append("ST_Intersects(r.geom, ST_MakeEnvelope(:x0, :y0, :x1, :y1, 4326))")
        params.update(
            {
                "x0": parsed_bbox[0],
                "y0": parsed_bbox[1],
                "x1": parsed_bbox[2],
                "y1": parsed_bbox[3],
            }
        )
    where_sql = " AND ".join(filters)

    if format == "geojson":
        sql = text(
            f"""
            SELECT
                r.id::text AS id,
                r.name,
                r.river_class,
                ROUND((r.length_m / 1000.0)::numeric, 2)::double precision AS length_km,
                r.source_feature_id,
                ST_AsGeoJSON(ST_SimplifyPreserveTopology(r.geom, 0.00015), 6) AS geom_json
            FROM public.rivers r
            WHERE {where_sql}
            ORDER BY CASE r.river_class WHEN 'river' THEN 1 WHEN 'canal' THEN 2 ELSE 3 END,
                     r.length_m DESC NULLS LAST
            LIMIT 1500
            """
        )
        rows = db.execute(sql, params).mappings().all()
        return {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "id": row["id"],
                    "properties": {
                        "id": row["id"],
                        "name": row["name"] or "Saluran tanpa nama (OSM)",
                        "river_class": row["river_class"],
                        "length_km": (
                            float(row["length_km"]) if row["length_km"] is not None else None
                        ),
                        "source_feature_id": row["source_feature_id"],
                        "data_origin": "reported",
                        "prototype_source": True,
                    },
                    "geometry": json.loads(row["geom_json"]),
                }
                for row in rows
            ],
        }

    total = int(
        db.execute(
            text(f"SELECT COUNT(*) FROM public.rivers r WHERE {where_sql}"), params
        ).scalar_one()
    )
    list_sql = text(
        f"""
        SELECT
            r.id,
            r.name,
            r.river_class,
            ROUND((r.length_m / 1000.0)::numeric, 2)::double precision AS length_km,
            r.source_feature_id
        FROM public.rivers r
        WHERE {where_sql}
        ORDER BY r.length_m DESC NULLS LAST
        LIMIT :limit OFFSET :offset
        """
    )
    rows = db.execute(list_sql, {**params, "limit": limit, "offset": offset}).mappings().all()
    return PaginatedResponse(
        data=[
            RiverOut(
                id=row["id"],
                name=row["name"],
                river_class=row["river_class"],
                length_km=float(row["length_km"]) if row["length_km"] is not None else None,
                source_feature_id=row["source_feature_id"],
            )
            for row in rows
        ],
        meta=PaginationMeta(total=total, limit=limit, offset=offset),
    )


@router.get("/facilities")
def list_facilities(
    facility_type: str | None = Query(default=None),
    admin_area_id: UUID | None = Query(default=None),
    within_region: bool = Query(default=False),
    bbox: str | None = Query(default=None),
    format: Literal["json", "geojson"] = Query(default="json"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _principal: AuthenticatedPrincipal | None = Depends(require_internal_read_access),
    db: Session = Depends(get_db),
) -> Any:
    """List critical facilities as paginated JSON or EPSG:4326 GeoJSON."""
    filters = ["f.is_current = true"]
    params: dict[str, Any] = {}
    if facility_type:
        filters.append("f.facility_type = :facility_type")
        params["facility_type"] = facility_type
    if admin_area_id:
        filters.append("f.admin_area_id = :admin_area_id")
        params["admin_area_id"] = str(admin_area_id)
    if within_region:
        filters.append("f.admin_area_id IS NOT NULL")
    parsed_bbox = _parse_bbox(bbox)
    if parsed_bbox is not None:
        filters.append("ST_Intersects(f.geom, ST_MakeEnvelope(:x0, :y0, :x1, :y1, 4326))")
        params.update(
            {
                "x0": parsed_bbox[0],
                "y0": parsed_bbox[1],
                "x1": parsed_bbox[2],
                "y1": parsed_bbox[3],
            }
        )
    where_sql = " AND ".join(filters)

    if format == "geojson":
        sql = text(
            f"""
            SELECT
                f.id::text AS id,
                f.name,
                f.facility_type,
                f.verification_status,
                f.admin_area_id::text AS admin_area_id,
                a.name AS admin_area_name,
                f.source_feature_id,
                ST_AsGeoJSON(f.geom, 6) AS geom_json
            FROM public.critical_facilities f
            LEFT JOIN public.administrative_areas a ON a.id = f.admin_area_id
            WHERE {where_sql}
            ORDER BY f.facility_type, f.name NULLS LAST
            LIMIT 2500
            """
        )
        rows = db.execute(sql, params).mappings().all()
        return {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "id": row["id"],
                    "properties": {
                        "id": row["id"],
                        "name": row["name"] or f"Fasilitas ({row['facility_type']})",
                        "facility_type": row["facility_type"],
                        "verification_status": row["verification_status"],
                        "admin_area_id": row["admin_area_id"],
                        "admin_area_name": row["admin_area_name"],
                        "in_admin_region": row["admin_area_id"] is not None,
                        "source_feature_id": row["source_feature_id"],
                        "data_origin": "reported",
                        "prototype_source": True,
                    },
                    "geometry": json.loads(row["geom_json"]),
                }
                for row in rows
            ],
        }

    total = int(
        db.execute(
            text(f"SELECT COUNT(*) FROM public.critical_facilities f WHERE {where_sql}"), params
        ).scalar_one()
    )
    list_sql = text(
        f"""
        SELECT
            f.id,
            f.name,
            f.facility_type,
            f.verification_status,
            f.admin_area_id,
            a.name AS admin_area_name,
            f.source_feature_id
        FROM public.critical_facilities f
        LEFT JOIN public.administrative_areas a ON a.id = f.admin_area_id
        WHERE {where_sql}
        ORDER BY f.facility_type, f.name NULLS LAST
        LIMIT :limit OFFSET :offset
        """
    )
    rows = db.execute(list_sql, {**params, "limit": limit, "offset": offset}).mappings().all()
    return PaginatedResponse(
        data=[
            FacilityOut(
                id=row["id"],
                name=row["name"],
                facility_type=row["facility_type"],
                verification_status=row["verification_status"],
                admin_area_id=row["admin_area_id"],
                admin_area_name=row["admin_area_name"],
                in_admin_region=row["admin_area_id"] is not None,
                source_feature_id=row["source_feature_id"],
            )
            for row in rows
        ],
        meta=PaginationMeta(total=total, limit=limit, offset=offset),
    )
