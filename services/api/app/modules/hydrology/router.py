"""Pydantic schemas and endpoint for GET /api/v1/hydrological-units (ADR-028)."""

from __future__ import annotations

import json
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import AppError
from app.core.responses import PaginatedResponse, PaginationMeta
from app.modules.auth.dependencies import require_internal_read_access
from app.modules.auth.service import AuthenticatedPrincipal
from app.modules.catalog.models import DataAsset, Dataset
from app.modules.hotspots.sempadan_enrichment import (
    SEMPADAN_DATASET_SLUG,
    SEMPADAN_DISPLAY_ASSET_KEY,
)
from app.storage.base import StorageBackend

router = APIRouter(prefix="/hydrological-units", tags=["hydrology"])

_SEMPADAN_GEOJSON_CACHE: dict[str, dict[str, Any]] = {}


class HydroUnitOut(BaseModel):
    id: UUID
    code: str
    name: str
    level: str
    role: str | None = None
    basin_group: str | None = None
    area_km2: float | None = None
    bbox: list[float] | None = None


@router.get("")
def list_hydrological_units(
    role: Literal["upstream", "reservoir_zone", "downstream", "local"] | None = Query(default=None),
    format: Literal["json", "geojson"] = Query(default="json"),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _principal: AuthenticatedPrincipal | None = Depends(require_internal_read_access),
    db: Session = Depends(get_db),
) -> Any:
    """List DAS/sub-DAS hydrological units as paginated JSON or GeoJSON FeatureCollection."""
    filters = ["h.is_current = true"]
    params: dict[str, Any] = {}
    if role:
        filters.append("h.role = :role")
        params["role"] = role
    where_sql = " AND ".join(filters)

    if format == "geojson":
        sql = text(
            f"""
            SELECT
                h.id::text AS id,
                h.code,
                h.name,
                h.level,
                h.role,
                h.attributes->>'basin_group' AS basin_group,
                ROUND((h.area_m2 / 1000000.0)::numeric, 2)::double precision AS area_km2,
                ST_AsGeoJSON(ST_SimplifyPreserveTopology(h.geom, 0.0005), 6) AS geom_json
            FROM public.hydrological_units h
            WHERE {where_sql}
            ORDER BY h.role, h.name
            LIMIT 200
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
                        "code": row["code"],
                        "name": row["name"],
                        "level": row["level"],
                        "role": row["role"],
                        "basin_group": row["basin_group"],
                        "area_km2": float(row["area_km2"]) if row["area_km2"] is not None else None,
                        "data_origin": "processed",
                        "prototype_source": True,
                    },
                    "geometry": json.loads(row["geom_json"]),
                }
                for row in rows
            ],
        }

    total = int(
        db.execute(
            text(f"SELECT COUNT(*) FROM public.hydrological_units h WHERE {where_sql}"),
            params,
        ).scalar_one()
    )
    list_sql = text(
        f"""
        SELECT
            h.id,
            h.code,
            h.name,
            h.level,
            h.role,
            h.attributes->>'basin_group' AS basin_group,
            ROUND((h.area_m2 / 1000000.0)::numeric, 2)::double precision AS area_km2,
            ST_XMin(h.geom) AS min_lon,
            ST_YMin(h.geom) AS min_lat,
            ST_XMax(h.geom) AS max_lon,
            ST_YMax(h.geom) AS max_lat
        FROM public.hydrological_units h
        WHERE {where_sql}
        ORDER BY h.role, h.name
        LIMIT :limit OFFSET :offset
        """
    )
    rows = db.execute(list_sql, {**params, "limit": limit, "offset": offset}).mappings().all()
    items = [
        HydroUnitOut(
            id=row["id"],
            code=row["code"],
            name=row["name"],
            level=row["level"],
            role=row["role"],
            basin_group=row["basin_group"],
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


@router.get("/sempadan-sungai")
def get_sempadan_sungai(
    request: Request,
    wadmkc: str | None = Query(
        default=None,
        description="Filter opsional nama kecamatan (WADMKC).",
    ),
    format: Literal["geojson"] = Query(default="geojson"),
    _principal: AuthenticatedPrincipal | None = Depends(require_internal_read_access),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Serve official RTRW 2025 Sempadan Sungai (KSMPDN=K09B) polygons as GeoJSON."""
    _ = format
    asset = db.execute(
        select(DataAsset)
        .join(Dataset, DataAsset.dataset_id == Dataset.id)
        .where(
            Dataset.slug == SEMPADAN_DATASET_SLUG,
            DataAsset.asset_key == SEMPADAN_DISPLAY_ASSET_KEY,
            DataAsset.is_current.is_(True),
        )
        .limit(1)
    ).scalar_one_or_none()
    if asset is None:
        raise AppError(
            status_code=404,
            title="Not Found",
            detail="Layer Sempadan Sungai (RTRW 2025) belum diimpor ke database.",
            error_code="sempadan-sungai-not-imported",
        )

    cache_key = asset.checksum_sha256 or str(asset.id)
    fc = _SEMPADAN_GEOJSON_CACHE.get(cache_key)
    if fc is None:
        if not asset.storage_uri:
            raise AppError(
                status_code=404,
                title="Not Found",
                detail="Lokasi berkas aset GeoJSON Sempadan Sungai belum tersedia.",
                error_code="sempadan-sungai-asset-missing",
            )
        storage: StorageBackend = request.app.state.storage
        geojson_path = storage.resolve_local_path(asset.storage_uri)
        if not geojson_path.exists():
            raise AppError(
                status_code=404,
                title="Not Found",
                detail="Berkas aset GeoJSON Sempadan Sungai tidak ditemukan di storage.",
                error_code="sempadan-sungai-asset-missing",
            )
        fc = json.loads(geojson_path.read_text(encoding="utf-8"))
        _SEMPADAN_GEOJSON_CACHE.clear()
        _SEMPADAN_GEOJSON_CACHE[cache_key] = fc

    if wadmkc:
        needle = wadmkc.strip().lower()
        features = [
            feat
            for feat in fc.get("features", [])
            if needle in str((feat.get("properties") or {}).get("wadmkc") or "").lower()
        ]
        return {"type": "FeatureCollection", "features": features}
    return fc
