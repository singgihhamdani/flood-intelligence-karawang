"""Endpoints for /api/v1/rivers and /api/v1/facilities (read + CRUD/verification)."""

from __future__ import annotations

import json
import uuid
from threading import Lock
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from geoalchemy2.elements import WKTElement
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.database import get_db, utc_now
from app.core.errors import AppError
from app.core.responses import ApiResponse, PaginatedResponse, PaginationMeta
from app.modules.audit.service import record_audit_log
from app.modules.auth.dependencies import (
    require_csrf,
    require_internal_read_access,
    require_permission,
)
from app.modules.auth.permissions import Permission
from app.modules.auth.service import AuthenticatedPrincipal
from app.modules.catalog.models import DataAsset, Dataset
from app.modules.reference.models import CriticalFacility
from app.modules.reference.schemas import (
    FacilityBulkVerifyIn,
    FacilityBulkVerifyOut,
    FacilityCreateIn,
    FacilityDeleteOut,
    FacilityOut,
    FacilityUpdateIn,
    FacilityVerifyIn,
    RiverOut,
)
from app.modules.regions.models import Region

router = APIRouter(tags=["reference"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client is not None else None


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


def _clean_note(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped if stripped else None


def _extract_facility_meta(attrs: dict[str, Any] | None) -> dict[str, Any]:
    raw = attrs if isinstance(attrs, dict) else {}
    return {
        "verification_note": raw.get("verification_note")
        if isinstance(raw.get("verification_note"), str)
        else None,
        "verified_by": raw.get("verified_by") if isinstance(raw.get("verified_by"), str) else None,
        "verified_at": raw.get("verified_at") if isinstance(raw.get("verified_at"), str) else None,
        "manual_override": bool(raw.get("manual_override", False)),
    }


def _row_to_facility_out(row: Any) -> FacilityOut:
    meta = _extract_facility_meta(row.get("attributes"))
    updated_at = row.get("updated_at")
    return FacilityOut(
        id=row["id"],
        name=row["name"],
        facility_type=row["facility_type"],
        verification_status=row["verification_status"],
        admin_area_id=row["admin_area_id"],
        admin_area_name=row["admin_area_name"],
        in_admin_region=row["admin_area_id"] is not None,
        source_feature_id=row["source_feature_id"],
        lon=round(float(row["lon"]), 6) if row.get("lon") is not None else None,
        lat=round(float(row["lat"]), 6) if row.get("lat") is not None else None,
        verification_note=meta["verification_note"],
        verified_by=meta["verified_by"],
        verified_at=meta["verified_at"],
        manual_override=meta["manual_override"],
        updated_at=updated_at.isoformat() if updated_at is not None else None,
    )


def _fetch_facility_row(db: Session, facility_id: UUID) -> Any | None:
    return (
        db.execute(
            text(
                """
                SELECT
                    f.id,
                    f.name,
                    f.facility_type,
                    f.verification_status,
                    f.admin_area_id,
                    a.name AS admin_area_name,
                    f.source_feature_id,
                    f.attributes,
                    f.updated_at,
                    ST_X(f.geom) AS lon,
                    ST_Y(f.geom) AS lat
                FROM public.critical_facilities f
                LEFT JOIN public.administrative_areas a ON a.id = f.admin_area_id
                WHERE f.id = :fid AND f.is_current = true
                """
            ),
            {"fid": str(facility_id)},
        )
        .mappings()
        .first()
    )


def _resolve_admin_area_id(db: Session, region_id: UUID, lon: float, lat: float) -> UUID | None:
    """Assign the containing village (or fallback district/regency) for a WGS84 point."""
    row = db.execute(
        text(
            """
            SELECT a.id
            FROM public.administrative_areas a
            WHERE a.region_id = :region_id
              AND a.is_current = true
              AND a.level IN ('village', 'district', 'regency')
              AND ST_Contains(a.geom, ST_SetSRID(ST_MakePoint(:lon, :lat), 4326))
            ORDER BY CASE a.level
                        WHEN 'village' THEN 1
                        WHEN 'district' THEN 2
                        ELSE 3
                     END
            LIMIT 1
            """
        ),
        {"region_id": str(region_id), "lon": lon, "lat": lat},
    ).scalar_one_or_none()
    return UUID(str(row)) if row is not None else None


def _resolve_facilities_source_asset_id(db: Session, region_id: UUID) -> UUID:
    """Reuse the active critical-facilities DataAsset, or create a manual asset if none exists."""
    existing = db.execute(
        text(
            """
            SELECT f.source_asset_id
            FROM public.critical_facilities f
            WHERE f.region_id = :region_id AND f.is_current = true
            ORDER BY f.updated_at DESC
            LIMIT 1
            """
        ),
        {"region_id": str(region_id)},
    ).scalar_one_or_none()
    if existing is not None:
        return UUID(str(existing))

    asset_row = db.execute(
        text(
            """
            SELECT da.id
            FROM public.data_assets da
            JOIN public.datasets d ON d.id = da.dataset_id
            WHERE da.is_current = true
              AND (d.slug LIKE '%critical-facilities%' OR d.slug = 'manual-critical-facilities')
            ORDER BY da.created_at DESC
            LIMIT 1
            """
        )
    ).scalar_one_or_none()
    if asset_row is not None:
        return UUID(str(asset_row))

    dataset = db.scalar(select(Dataset).where(Dataset.slug == "manual-critical-facilities"))
    if dataset is None:
        dataset = Dataset(
            slug="manual-critical-facilities",
            name="Fasilitas Penting (Input Manual)",
            provider="Operator / Analis Internal",
            source_type="field_survey",
            data_type="vector",
            data_origin="reported",
            layer_group="buildings_population",
            license="Internal",
            status="available",
            quality_status="passed",
            visibility="internal",
            prototype_source=False,
        )
        db.add(dataset)
        db.flush()

    asset = DataAsset(
        dataset_id=dataset.id,
        version=1,
        asset_key="manual-critical-facilities-v1",
        asset_type="postgis_table",
        crs_epsg=4326,
        status="active",
        is_current=True,
    )
    db.add(asset)
    db.flush()
    return asset.id


_RIVERS_GEOJSON_CACHE: dict[tuple[str | None, int, str], dict[str, Any]] = {}
_RIVERS_GEOJSON_CACHE_LOCK = Lock()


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
    """List official/OSM rivers & canals as paginated JSON or simplified EPSG:4326 GeoJSON."""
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
        cache_key: tuple[str | None, int, str] | None = None
        if parsed_bbox is None:
            sig_row = (
                db.execute(
                    text(
                        f"SELECT COUNT(*)::int AS cnt, "
                        f"COALESCE(MAX(r.created_at)::text, '') AS max_ts "
                        f"FROM public.rivers r WHERE {where_sql}"
                    ),
                    params,
                )
                .mappings()
                .first()
            )
            if sig_row is not None:
                cache_key = (river_class, int(sig_row["cnt"]), str(sig_row["max_ts"]))
                with _RIVERS_GEOJSON_CACHE_LOCK:
                    cached = _RIVERS_GEOJSON_CACHE.get(cache_key)
                    if cached is not None:
                        return cached

        sql = text(
            f"""
            SELECT
                r.id::text AS id,
                r.name,
                r.river_class,
                ROUND((r.length_m / 1000.0)::numeric, 2)::double precision AS length_km,
                r.source_feature_id,
                r.attributes,
                ST_AsGeoJSON(ST_SimplifyPreserveTopology(r.geom, 0.00018), 5) AS geom_json
            FROM public.rivers r
            WHERE {where_sql}
            ORDER BY CASE r.river_class
                        WHEN 'river' THEN 1
                        WHEN 'canal' THEN 2
                        WHEN 'drain' THEN 3
                        ELSE 4
                     END,
                     r.length_m DESC NULLS LAST
            """
        )
        rows = db.execute(sql, params).mappings().all()
        payload = {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "id": row["id"],
                    "properties": {
                        "id": row["id"],
                        "name": row["name"] or "Sungai/saluran tanpa nama",
                        "river_class": row["river_class"],
                        "length_km": (
                            float(row["length_km"]) if row["length_km"] is not None else None
                        ),
                        "source_feature_id": row["source_feature_id"],
                        "data_origin": "reported",
                        "prototype_source": bool(
                            (row["attributes"] or {}).get("prototype_source", True)
                        ),
                    },
                    "geometry": json.loads(row["geom_json"]),
                }
                for row in rows
            ],
        }
        if cache_key is not None:
            with _RIVERS_GEOJSON_CACHE_LOCK:
                if len(_RIVERS_GEOJSON_CACHE) > 8:
                    _RIVERS_GEOJSON_CACHE.clear()
                _RIVERS_GEOJSON_CACHE[cache_key] = payload
        return payload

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
    verification_status: Literal["unverified", "verified"] | None = Query(default=None),
    admin_area_id: UUID | None = Query(default=None),
    within_region: bool = Query(default=False),
    q: str | None = Query(default=None, max_length=120),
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
    if verification_status:
        filters.append("f.verification_status = :verification_status")
        params["verification_status"] = verification_status
    if admin_area_id:
        filters.append("f.admin_area_id = :admin_area_id")
        params["admin_area_id"] = str(admin_area_id)
    if within_region:
        filters.append("f.admin_area_id IS NOT NULL")
    if q and q.strip():
        filters.append(
            "("
            "COALESCE(f.name, '') ILIKE :q OR "
            "COALESCE(a.name, '') ILIKE :q OR "
            "COALESCE(f.source_feature_id, '') ILIKE :q"
            ")"
        )
        params["q"] = f"%{q.strip()}%"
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
                f.attributes,
                f.updated_at,
                ST_X(f.geom) AS lon,
                ST_Y(f.geom) AS lat,
                ST_AsGeoJSON(f.geom, 6) AS geom_json
            FROM public.critical_facilities f
            LEFT JOIN public.administrative_areas a ON a.id = f.admin_area_id
            WHERE {where_sql}
            ORDER BY f.facility_type, f.name NULLS LAST
            LIMIT 2500
            """
        )
        rows = db.execute(sql, params).mappings().all()
        features = []
        for row in rows:
            meta = _extract_facility_meta(row["attributes"])
            features.append(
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
                        "lon": round(float(row["lon"]), 6) if row["lon"] is not None else None,
                        "lat": round(float(row["lat"]), 6) if row["lat"] is not None else None,
                        "verification_note": meta["verification_note"],
                        "verified_by": meta["verified_by"],
                        "verified_at": meta["verified_at"],
                        "manual_override": meta["manual_override"],
                        "updated_at": (
                            row["updated_at"].isoformat() if row["updated_at"] is not None else None
                        ),
                        "data_origin": "reported",
                        "prototype_source": row["verification_status"] != "verified",
                    },
                    "geometry": json.loads(row["geom_json"]),
                }
            )
        return {
            "type": "FeatureCollection",
            "features": features,
        }

    total = int(
        db.execute(
            text(
                f"SELECT COUNT(*) FROM public.critical_facilities f "
                f"LEFT JOIN public.administrative_areas a ON a.id = f.admin_area_id "
                f"WHERE {where_sql}"
            ),
            params,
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
            f.source_feature_id,
            f.attributes,
            f.updated_at,
            ST_X(f.geom) AS lon,
            ST_Y(f.geom) AS lat
        FROM public.critical_facilities f
        LEFT JOIN public.administrative_areas a ON a.id = f.admin_area_id
        WHERE {where_sql}
        ORDER BY f.facility_type, f.name NULLS LAST
        LIMIT :limit OFFSET :offset
        """
    )
    rows = db.execute(list_sql, {**params, "limit": limit, "offset": offset}).mappings().all()
    return PaginatedResponse(
        data=[_row_to_facility_out(row) for row in rows],
        meta=PaginationMeta(total=total, limit=limit, offset=offset),
    )


@router.post("/facilities/bulk-verify", response_model=ApiResponse[FacilityBulkVerifyOut])
def bulk_verify_facilities(
    payload: FacilityBulkVerifyIn,
    request: Request,
    _csrf: None = Depends(require_csrf),
    principal: AuthenticatedPrincipal = Depends(require_permission(Permission.MANAGE_DATA)),
    db: Session = Depends(get_db),
) -> ApiResponse[FacilityBulkVerifyOut]:
    """Bulk-update verification_status for up to 100 active critical facilities."""
    unique_ids = list(dict.fromkeys(payload.facility_ids))
    facilities = (
        db.execute(
            select(CriticalFacility).where(
                CriticalFacility.id.in_(unique_ids),
                CriticalFacility.is_current.is_(True),
            )
        )
        .scalars()
        .all()
    )

    now = utc_now()
    note = _clean_note(payload.verification_note)
    updated_ids: list[UUID] = []

    for facility in facilities:
        attrs = dict(facility.attributes or {})
        attrs["manual_override"] = True
        if note is not None:
            attrs["verification_note"] = note
        elif payload.verification_note is not None:
            attrs.pop("verification_note", None)

        facility.verification_status = payload.verification_status
        if payload.verification_status == "verified":
            attrs["verified_by"] = principal.full_name or principal.email
            attrs["verified_by_id"] = str(principal.id)
            attrs["verified_at"] = now.isoformat()
        else:
            attrs.pop("verified_by", None)
            attrs.pop("verified_by_id", None)
            attrs.pop("verified_at", None)

        facility.attributes = attrs
        facility.updated_at = now
        updated_ids.append(facility.id)

    db.flush()

    if updated_ids:
        record_audit_log(
            db,
            action="facility.bulk_verify",
            entity_type="critical_facility",
            entity_id=None,
            actor_user_id=principal.id,
            request_id=getattr(request.state, "request_id", None),
            ip_address=_client_ip(request),
            details={
                "to_status": payload.verification_status,
                "updated_count": len(updated_ids),
                "facility_ids": [str(fid) for fid in updated_ids],
                "verification_note": note,
            },
        )
    db.commit()

    return ApiResponse(
        data=FacilityBulkVerifyOut(
            updated_count=len(updated_ids),
            verification_status=payload.verification_status,
            updated_ids=updated_ids,
        )
    )


@router.get("/facilities/{facility_id}", response_model=ApiResponse[FacilityOut])
def get_facility(
    facility_id: UUID,
    _principal: AuthenticatedPrincipal | None = Depends(require_internal_read_access),
    db: Session = Depends(get_db),
) -> ApiResponse[FacilityOut]:
    """Retrieve a single active critical facility by ID."""
    row = _fetch_facility_row(db, facility_id)
    if row is None:
        raise AppError(
            status_code=404,
            title="Not Found",
            detail="Fasilitas tidak ditemukan atau sudah dinonaktifkan.",
            error_code="facility-not-found",
        )
    return ApiResponse(data=_row_to_facility_out(row))


@router.post("/facilities", response_model=ApiResponse[FacilityOut], status_code=201)
def create_facility(
    payload: FacilityCreateIn,
    request: Request,
    _csrf: None = Depends(require_csrf),
    principal: AuthenticatedPrincipal = Depends(require_permission(Permission.MANAGE_DATA)),
    db: Session = Depends(get_db),
) -> ApiResponse[FacilityOut]:
    """Create a new manual critical facility with automatic admin-area assignment and audit log."""
    region_code = request.app.state.region_config.code
    region = db.scalar(select(Region).where(Region.code == region_code))
    if region is None:
        raise AppError(
            status_code=404,
            title="Region Not Found",
            detail=f"Wilayah aktif '{region_code}' belum terdaftar di basis data.",
            error_code="region-not-found",
        )

    now = utc_now()
    facility_id = uuid.uuid4()
    source_asset_id = _resolve_facilities_source_asset_id(db, region.id)
    admin_area_id = _resolve_admin_area_id(db, region.id, payload.lon, payload.lat)
    note = _clean_note(payload.verification_note)

    attrs: dict[str, Any] = {
        "manual_override": True,
        "created_by": principal.full_name or principal.email,
        "created_by_id": str(principal.id),
    }
    if note is not None:
        attrs["verification_note"] = note
    if payload.verification_status == "verified":
        attrs["verified_by"] = principal.full_name or principal.email
        attrs["verified_by_id"] = str(principal.id)
        attrs["verified_at"] = now.isoformat()

    facility = CriticalFacility(
        id=facility_id,
        region_id=region.id,
        name=payload.name.strip(),
        facility_type=payload.facility_type,
        geom=WKTElement(f"POINT({payload.lon} {payload.lat})", srid=4326),
        admin_area_id=admin_area_id,
        source_asset_id=source_asset_id,
        source_feature_id=f"manual/{facility_id}",
        verification_status=payload.verification_status,
        attributes=attrs,
        is_current=True,
        created_at=now,
        updated_at=now,
    )
    db.add(facility)
    db.flush()

    record_audit_log(
        db,
        action="facility.create",
        entity_type="critical_facility",
        entity_id=str(facility.id),
        actor_user_id=principal.id,
        request_id=getattr(request.state, "request_id", None),
        ip_address=_client_ip(request),
        details={
            "name": facility.name,
            "facility_type": facility.facility_type,
            "verification_status": facility.verification_status,
            "lon": round(payload.lon, 6),
            "lat": round(payload.lat, 6),
            "admin_area_id": str(admin_area_id) if admin_area_id else None,
            "verification_note": note,
        },
    )
    db.commit()

    row = _fetch_facility_row(db, facility.id)
    assert row is not None
    return ApiResponse(data=_row_to_facility_out(row))


@router.patch("/facilities/{facility_id}", response_model=ApiResponse[FacilityOut])
def update_facility(
    facility_id: UUID,
    payload: FacilityUpdateIn,
    request: Request,
    _csrf: None = Depends(require_csrf),
    principal: AuthenticatedPrincipal = Depends(require_permission(Permission.MANAGE_DATA)),
    db: Session = Depends(get_db),
) -> ApiResponse[FacilityOut]:
    """Update facility attributes, verification status, and/or coordinates with audit logging."""
    facility = db.scalar(
        select(CriticalFacility).where(
            CriticalFacility.id == facility_id,
            CriticalFacility.is_current.is_(True),
        )
    )
    if facility is None:
        raise AppError(
            status_code=404,
            title="Not Found",
            detail="Fasilitas tidak ditemukan atau sudah dinonaktifkan.",
            error_code="facility-not-found",
        )

    if (payload.lon is None) != (payload.lat is None):
        raise AppError(
            status_code=422,
            title="Validation Error",
            detail="Koordinat lon dan lat harus dikirim bersamaan saat mengubah lokasi.",
            error_code="incomplete-coordinates",
        )

    before_row = _fetch_facility_row(db, facility_id)
    assert before_row is not None
    before_snapshot = {
        "name": facility.name,
        "facility_type": facility.facility_type,
        "verification_status": facility.verification_status,
        "lon": round(float(before_row["lon"]), 6) if before_row["lon"] is not None else None,
        "lat": round(float(before_row["lat"]), 6) if before_row["lat"] is not None else None,
        "admin_area_id": str(facility.admin_area_id) if facility.admin_area_id else None,
    }

    now = utc_now()
    attrs = dict(facility.attributes or {})
    attrs["manual_override"] = True
    attrs["updated_by"] = principal.full_name or principal.email
    attrs["updated_by_id"] = str(principal.id)

    if payload.name is not None:
        cleaned_name = payload.name.strip()
        if len(cleaned_name) < 2:
            raise AppError(
                status_code=422,
                title="Validation Error",
                detail="Nama fasilitas minimal 2 karakter.",
                error_code="invalid-facility-name",
            )
        facility.name = cleaned_name

    if payload.facility_type is not None:
        facility.facility_type = payload.facility_type

    if payload.lon is not None and payload.lat is not None:
        facility.geom = WKTElement(f"POINT({payload.lon} {payload.lat})", srid=4326)
        facility.admin_area_id = _resolve_admin_area_id(
            db, facility.region_id, payload.lon, payload.lat
        )

    if payload.verification_note is not None:
        note = _clean_note(payload.verification_note)
        if note is None:
            attrs.pop("verification_note", None)
        else:
            attrs["verification_note"] = note

    if payload.verification_status is not None:
        facility.verification_status = payload.verification_status
        if payload.verification_status == "verified":
            attrs["verified_by"] = principal.full_name or principal.email
            attrs["verified_by_id"] = str(principal.id)
            attrs["verified_at"] = now.isoformat()
        else:
            attrs.pop("verified_by", None)
            attrs.pop("verified_by_id", None)
            attrs.pop("verified_at", None)

    facility.attributes = attrs
    facility.updated_at = now
    db.flush()

    after_row = _fetch_facility_row(db, facility_id)
    assert after_row is not None
    after_snapshot = {
        "name": facility.name,
        "facility_type": facility.facility_type,
        "verification_status": facility.verification_status,
        "lon": round(float(after_row["lon"]), 6) if after_row["lon"] is not None else None,
        "lat": round(float(after_row["lat"]), 6) if after_row["lat"] is not None else None,
        "admin_area_id": str(facility.admin_area_id) if facility.admin_area_id else None,
        "verification_note": attrs.get("verification_note"),
    }

    record_audit_log(
        db,
        action="facility.update",
        entity_type="critical_facility",
        entity_id=str(facility.id),
        actor_user_id=principal.id,
        request_id=getattr(request.state, "request_id", None),
        ip_address=_client_ip(request),
        details={"before": before_snapshot, "after": after_snapshot},
    )
    db.commit()

    return ApiResponse(data=_row_to_facility_out(after_row))


@router.post("/facilities/{facility_id}/verify", response_model=ApiResponse[FacilityOut])
def verify_facility(
    facility_id: UUID,
    payload: FacilityVerifyIn,
    request: Request,
    _csrf: None = Depends(require_csrf),
    principal: AuthenticatedPrincipal = Depends(require_permission(Permission.MANAGE_DATA)),
    db: Session = Depends(get_db),
) -> ApiResponse[FacilityOut]:
    """Toggle verification_status ('verified' or 'unverified') with audit trail."""
    facility = db.scalar(
        select(CriticalFacility).where(
            CriticalFacility.id == facility_id,
            CriticalFacility.is_current.is_(True),
        )
    )
    if facility is None:
        raise AppError(
            status_code=404,
            title="Not Found",
            detail="Fasilitas tidak ditemukan atau sudah dinonaktifkan.",
            error_code="facility-not-found",
        )

    previous_status = facility.verification_status
    now = utc_now()
    attrs = dict(facility.attributes or {})
    attrs["manual_override"] = True
    note = _clean_note(payload.verification_note)
    if note is not None:
        attrs["verification_note"] = note
    elif payload.verification_note is not None:
        attrs.pop("verification_note", None)

    facility.verification_status = payload.verification_status
    if payload.verification_status == "verified":
        attrs["verified_by"] = principal.full_name or principal.email
        attrs["verified_by_id"] = str(principal.id)
        attrs["verified_at"] = now.isoformat()
    else:
        attrs.pop("verified_by", None)
        attrs.pop("verified_by_id", None)
        attrs.pop("verified_at", None)

    facility.attributes = attrs
    facility.updated_at = now
    db.flush()

    record_audit_log(
        db,
        action="facility.verify",
        entity_type="critical_facility",
        entity_id=str(facility.id),
        actor_user_id=principal.id,
        request_id=getattr(request.state, "request_id", None),
        ip_address=_client_ip(request),
        details={
            "from_status": previous_status,
            "to_status": payload.verification_status,
            "verification_note": attrs.get("verification_note"),
        },
    )
    db.commit()

    row = _fetch_facility_row(db, facility_id)
    assert row is not None
    return ApiResponse(data=_row_to_facility_out(row))


@router.delete("/facilities/{facility_id}", response_model=ApiResponse[FacilityDeleteOut])
def deactivate_facility(
    facility_id: UUID,
    request: Request,
    reason: str | None = Query(default=None, max_length=500),
    _csrf: None = Depends(require_csrf),
    principal: AuthenticatedPrincipal = Depends(require_permission(Permission.MANAGE_DATA)),
    db: Session = Depends(get_db),
) -> ApiResponse[FacilityDeleteOut]:
    """Soft-delete a critical facility (is_current = false), preserving historical integrity."""
    facility = db.scalar(
        select(CriticalFacility).where(
            CriticalFacility.id == facility_id,
            CriticalFacility.is_current.is_(True),
        )
    )
    if facility is None:
        raise AppError(
            status_code=404,
            title="Not Found",
            detail="Fasilitas tidak ditemukan atau sudah dinonaktifkan.",
            error_code="facility-not-found",
        )

    now = utc_now()
    cleaned_reason = _clean_note(reason)
    attrs = dict(facility.attributes or {})
    attrs["manual_override"] = True
    attrs["deactivated_by"] = principal.full_name or principal.email
    attrs["deactivated_by_id"] = str(principal.id)
    attrs["deactivated_at"] = now.isoformat()
    if cleaned_reason is not None:
        attrs["deactivated_reason"] = cleaned_reason

    facility.is_current = False
    facility.attributes = attrs
    facility.updated_at = now
    db.flush()

    record_audit_log(
        db,
        action="facility.deactivate",
        entity_type="critical_facility",
        entity_id=str(facility.id),
        actor_user_id=principal.id,
        request_id=getattr(request.state, "request_id", None),
        ip_address=_client_ip(request),
        details={
            "name": facility.name,
            "facility_type": facility.facility_type,
            "reason": cleaned_reason,
        },
    )
    db.commit()

    return ApiResponse(
        data=FacilityDeleteOut(
            id=facility.id,
            is_current=False,
            deactivated_at=now.isoformat(),
        )
    )
