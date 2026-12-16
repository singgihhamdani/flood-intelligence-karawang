"""Endpoints for GET /api/v1/areas, /areas/search, and /areas/{id}."""

from __future__ import annotations

import json
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import AppError
from app.core.responses import ApiResponse, PaginatedResponse, PaginationMeta
from app.modules.areas.schemas import AreaDetailOut, AreaSummaryOut
from app.modules.auth.dependencies import require_internal_read_access
from app.modules.auth.service import AuthenticatedPrincipal

router = APIRouter(prefix="/areas", tags=["areas"])


@router.get("/search", response_model=ApiResponse[list[AreaSummaryOut]])
def search_areas(
    q: str = Query(..., min_length=1, max_length=120),
    level: Literal["regency", "district", "village"] | None = Query(default=None),
    limit: int = Query(default=15, ge=1, le=50),
    _principal: AuthenticatedPrincipal | None = Depends(require_internal_read_access),
    db: Session = Depends(get_db),
) -> ApiResponse[list[AreaSummaryOut]]:
    """Search Kabupaten/Kecamatan/Desa using PostgreSQL pg_trgm similarity + ILIKE."""
    term = q.strip()
    if not term:
        return ApiResponse(data=[])

    level_clause = "AND a.level = :level" if level else ""
    sql = text(
        f"""
        SELECT
            a.id,
            a.code,
            a.name,
            a.level,
            a.village_type,
            a.parent_id,
            p.name AS parent_name,
            ROUND((a.area_m2 / 1000000.0)::numeric, 2)::double precision AS area_km2,
            ST_XMin(a.geom) AS min_lon,
            ST_YMin(a.geom) AS min_lat,
            ST_XMax(a.geom) AS max_lon,
            ST_YMax(a.geom) AS max_lat,
            GREATEST(similarity(a.name, :q), CASE WHEN a.name ILIKE :prefix THEN 1.0 ELSE 0.0 END)
                AS score
        FROM public.administrative_areas a
        LEFT JOIN public.administrative_areas p ON p.id = a.parent_id
        WHERE a.is_current = true
          {level_clause}
          AND (a.name ILIKE :like_q OR a.code ILIKE :like_q OR a.name % :q)
        ORDER BY score DESC,
                 CASE a.level WHEN 'regency' THEN 1 WHEN 'district' THEN 2 ELSE 3 END,
                 a.name ASC
        LIMIT :limit
        """
    )
    params: dict[str, Any] = {
        "q": term,
        "prefix": f"{term}%",
        "like_q": f"%{term}%",
        "limit": limit,
    }
    if level:
        params["level"] = level

    rows = db.execute(sql, params).mappings().all()
    items = [
        AreaSummaryOut(
            id=row["id"],
            code=row["code"],
            name=row["name"],
            level=row["level"],
            village_type=row["village_type"],
            parent_id=row["parent_id"],
            parent_name=row["parent_name"],
            area_km2=float(row["area_km2"]) if row["area_km2"] is not None else None,
            bbox=[
                round(float(row["min_lon"]), 6),
                round(float(row["min_lat"]), 6),
                round(float(row["max_lon"]), 6),
                round(float(row["max_lat"]), 6),
            ],
        )
        for row in rows
    ]
    return ApiResponse(data=items)


@router.get("")
def list_areas(
    level: Literal["regency", "district", "village"] | None = Query(default=None),
    parent_id: UUID | None = Query(default=None),
    format: Literal["json", "geojson"] = Query(default="json"),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _principal: AuthenticatedPrincipal | None = Depends(require_internal_read_access),
    db: Session = Depends(get_db),
) -> Any:
    """List administrative areas (paginated JSON or simplified EPSG:4326 GeoJSON)."""
    filters = ["a.is_current = true"]
    params: dict[str, Any] = {}
    if level:
        filters.append("a.level = :level")
        params["level"] = level
    if parent_id:
        filters.append("a.parent_id = :parent_id")
        params["parent_id"] = str(parent_id)
    where_sql = " AND ".join(filters)

    if format == "geojson":
        sql = text(
            f"""
            SELECT
                a.id::text AS id,
                a.code,
                a.name,
                a.level,
                a.village_type,
                a.parent_id::text AS parent_id,
                p.name AS parent_name,
                ROUND((a.area_m2 / 1000000.0)::numeric, 2)::double precision AS area_km2,
                ST_AsGeoJSON(COALESCE(a.geom_display, a.geom), 6) AS geom_json
            FROM public.administrative_areas a
            LEFT JOIN public.administrative_areas p ON p.id = a.parent_id
            WHERE {where_sql}
            ORDER BY a.level, a.name
            LIMIT 500
            """
        )
        rows = db.execute(sql, params).mappings().all()
        features = [
            {
                "type": "Feature",
                "id": row["id"],
                "properties": {
                    "id": row["id"],
                    "code": row["code"],
                    "name": row["name"],
                    "level": row["level"],
                    "village_type": row["village_type"],
                    "parent_id": row["parent_id"],
                    "parent_name": row["parent_name"],
                    "area_km2": float(row["area_km2"]) if row["area_km2"] is not None else None,
                    "data_origin": "reported",
                    "prototype_source": True,
                },
                "geometry": json.loads(row["geom_json"]),
            }
            for row in rows
        ]
        return {"type": "FeatureCollection", "features": features}

    total = int(
        db.execute(
            text(f"SELECT COUNT(*) FROM public.administrative_areas a WHERE {where_sql}"),
            params,
        ).scalar_one()
    )
    list_sql = text(
        f"""
        SELECT
            a.id,
            a.code,
            a.name,
            a.level,
            a.village_type,
            a.parent_id,
            p.name AS parent_name,
            ROUND((a.area_m2 / 1000000.0)::numeric, 2)::double precision AS area_km2,
            ST_XMin(a.geom) AS min_lon,
            ST_YMin(a.geom) AS min_lat,
            ST_XMax(a.geom) AS max_lon,
            ST_YMax(a.geom) AS max_lat
        FROM public.administrative_areas a
        LEFT JOIN public.administrative_areas p ON p.id = a.parent_id
        WHERE {where_sql}
        ORDER BY CASE a.level WHEN 'regency' THEN 1 WHEN 'district' THEN 2 ELSE 3 END, a.name
        LIMIT :limit OFFSET :offset
        """
    )
    rows = db.execute(list_sql, {**params, "limit": limit, "offset": offset}).mappings().all()
    items = [
        AreaSummaryOut(
            id=row["id"],
            code=row["code"],
            name=row["name"],
            level=row["level"],
            village_type=row["village_type"],
            parent_id=row["parent_id"],
            parent_name=row["parent_name"],
            area_km2=float(row["area_km2"]) if row["area_km2"] is not None else None,
            bbox=[
                round(float(row["min_lon"]), 6),
                round(float(row["min_lat"]), 6),
                round(float(row["max_lon"]), 6),
                round(float(row["max_lat"]), 6),
            ],
        )
        for row in rows
    ]
    return PaginatedResponse(
        data=items,
        meta=PaginationMeta(total=total, limit=limit, offset=offset),
    )


@router.get("/{area_id}", response_model=ApiResponse[AreaDetailOut])
def get_area(
    area_id: UUID,
    _principal: AuthenticatedPrincipal | None = Depends(require_internal_read_access),
    db: Session = Depends(get_db),
) -> ApiResponse[AreaDetailOut]:
    """Return details, bbox, area, and child count for a single administrative area."""
    sql = text(
        """
        SELECT
            a.id,
            a.code,
            a.name,
            a.level,
            a.village_type,
            a.parent_id,
            p.name AS parent_name,
            a.source_asset_id,
            ROUND((a.area_m2 / 1000000.0)::numeric, 2)::double precision AS area_km2,
            ST_XMin(a.geom) AS min_lon,
            ST_YMin(a.geom) AS min_lat,
            ST_XMax(a.geom) AS max_lon,
            ST_YMax(a.geom) AS max_lat,
            (
                SELECT COUNT(*)
                FROM public.administrative_areas c
                WHERE c.parent_id = a.id AND c.is_current = true
            ) AS child_count
        FROM public.administrative_areas a
        LEFT JOIN public.administrative_areas p ON p.id = a.parent_id
        WHERE a.id = :area_id
        LIMIT 1
        """
    )
    row = db.execute(sql, {"area_id": str(area_id)}).mappings().first()
    if row is None:
        raise AppError(
            status_code=404,
            title="Not Found",
            detail=f"Administrative area '{area_id}' was not found.",
            error_code="area-not-found",
        )
    return ApiResponse(
        data=AreaDetailOut(
            id=row["id"],
            code=row["code"],
            name=row["name"],
            level=row["level"],
            village_type=row["village_type"],
            parent_id=row["parent_id"],
            parent_name=row["parent_name"],
            area_km2=float(row["area_km2"]) if row["area_km2"] is not None else None,
            bbox=[
                round(float(row["min_lon"]), 6),
                round(float(row["min_lat"]), 6),
                round(float(row["max_lon"]), 6),
                round(float(row["max_lat"]), 6),
            ],
            child_count=int(row["child_count"]),
            source_asset_id=row["source_asset_id"],
            prototype_source=True,
        )
    )
