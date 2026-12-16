"""Router for /api/v1/exposure and PostGIS ST_AsMVT /api/v1/tiles/buildings/{z}/{x}/{y}.pbf."""

from __future__ import annotations

import json
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.responses import ApiResponse
from app.modules.auth.dependencies import require_internal_read_access
from app.modules.auth.service import AuthenticatedPrincipal
from app.modules.exposure.schemas import ExposureScopeTotalsOut, ExposureSummaryOut

router = APIRouter(tags=["exposure"])

_MVT_CONTENT_TYPE = "application/vnd.mapbox-vector-tile"


def _classify_building_exposure_band(count: float) -> str:
    if count <= 0:
        return "none"
    if count <= 25:
        return "low"
    if count <= 150:
        return "moderate"
    return "high"


@router.get("/exposure/summary", response_model=ApiResponse[ExposureSummaryOut])
def get_exposure_summary(
    request: Request,
    _principal: AuthenticatedPrincipal | None = Depends(require_internal_read_access),
    db: Session = Depends(get_db),
) -> ApiResponse[ExposureSummaryOut]:
    """Return latest AOI-wide non-official exposure totals (settlement/mixed vs all active)."""
    region_code = request.app.state.region_config.code
    run_row = (
        db.execute(
            text(
                """
                SELECT ar.id, ar.created_at, ar.validation_status, ar.limitations
                FROM public.analysis_runs ar
                JOIN public.regions r ON r.id = ar.region_id
                WHERE r.code = :region_code
                  AND ar.analysis_type = 'exposure'
                  AND ar.status = 'completed'
                ORDER BY ar.created_at DESC
                LIMIT 1
                """
            ),
            {"region_code": region_code},
        )
        .mappings()
        .first()
    )
    if run_row is None:
        return ApiResponse(
            data=ExposureSummaryOut(
                status="unavailable",
                limitations=(
                    "Data paparan belum dihitung — memerlukan impor PD-08, PD-11, PD-12 "
                    "dan eksekusi overlay EPSG:32748."
                ),
            )
        )

    rows = (
        db.execute(
            text(
                """
                SELECT land_scope, exposure_type, value, total_in_area
                FROM public.exposure_results
                WHERE analysis_run_id = :run_id
                  AND admin_area_id IS NULL
                """
            ),
            {"run_id": str(run_row["id"])},
        )
        .mappings()
        .all()
    )

    by_scope: dict[str, dict[str, tuple[float, float]]] = {}
    for r in rows:
        scope = str(r["land_scope"])
        by_scope.setdefault(scope, {})[str(r["exposure_type"])] = (
            float(r["value"] or 0.0),
            float(r["total_in_area"] or 0.0),
        )

    def _build_scope(
        scope: Literal["settlement_and_mixed", "all_active"],
    ) -> ExposureScopeTotalsOut | None:
        m = by_scope.get(scope)
        if not m:
            return None
        bldg_v, bldg_t = m.get("buildings", (0.0, 0.0))
        barea_v, _ = m.get("building_area", (0.0, 0.0))
        pop_v, pop_t = m.get("population", (0.0, 0.0))
        fac_v, fac_t = m.get("facilities", (0.0, 0.0))
        return ExposureScopeTotalsOut(
            land_scope=scope,
            buildings=int(round(bldg_v)),
            building_area_m2=round(barea_v, 1),
            population_estimated=round(pop_v, 1),
            facilities=int(round(fac_v)),
            total_buildings_in_aoi=int(round(bldg_t)),
            total_population_in_aoi=round(pop_t, 1),
            total_facilities_in_aoi=int(round(fac_t)),
        )

    return ApiResponse(
        data=ExposureSummaryOut(
            status="available",
            analysis_run_id=str(run_row["id"]),
            computed_at=run_row["created_at"].isoformat(),
            validation_status=str(run_row["validation_status"]),
            limitations=str(run_row["limitations"]),
            settlement_and_mixed=_build_scope("settlement_and_mixed"),
            all_active=_build_scope("all_active"),
        )
    )


@router.get("/exposure/villages", response_model=None)
def get_village_exposure_geojson(
    request: Request,
    land_scope: Literal["settlement_and_mixed", "all_active"] = Query(
        default="settlement_and_mixed"
    ),
    format: Literal["geojson", "json"] = Query(default="geojson"),
    _principal: AuthenticatedPrincipal | None = Depends(require_internal_read_access),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return village-level exposure choropleth (GeoJSON or JSON list)."""
    region_code = request.app.state.region_config.code
    rows = (
        db.execute(
            text(
                """
                WITH latest_run AS (
                    SELECT ar.id
                    FROM public.analysis_runs ar
                    JOIN public.regions r ON r.id = ar.region_id
                    WHERE r.code = :region_code
                      AND ar.analysis_type = 'exposure'
                      AND ar.status = 'completed'
                    ORDER BY ar.created_at DESC
                    LIMIT 1
                ),
                pivoted AS (
                    SELECT
                        admin_area_id,
                        COALESCE(
                            MAX(value) FILTER (WHERE exposure_type = 'buildings'), 0.0
                        ) AS exp_bldg,
                        COALESCE(
                            MAX(value) FILTER (WHERE exposure_type = 'building_area'), 0.0
                        ) AS exp_barea,
                        COALESCE(
                            MAX(value) FILTER (WHERE exposure_type = 'population'), 0.0
                        ) AS exp_pop,
                        COALESCE(
                            MAX(value) FILTER (WHERE exposure_type = 'facilities'), 0.0
                        ) AS exp_fac
                    FROM public.exposure_results
                    WHERE analysis_run_id = (SELECT id FROM latest_run)
                      AND land_scope = :land_scope
                      AND admin_area_id IS NOT NULL
                    GROUP BY admin_area_id
                )
                SELECT
                    v.id,
                    v.code,
                    v.name AS village_name,
                    COALESCE(d.name, '—') AS district_name,
                    p.exp_bldg,
                    p.exp_barea,
                    p.exp_pop,
                    p.exp_fac,
                    CASE WHEN :want_geojson
                         THEN ST_AsGeoJSON(COALESCE(v.geom_display, v.geom), 5)
                         ELSE NULL END AS geom_json
                FROM pivoted p
                JOIN public.administrative_areas v ON v.id = p.admin_area_id
                LEFT JOIN public.administrative_areas d ON d.id = v.parent_id
                WHERE v.level = 'village' AND v.is_current = true
                ORDER BY p.exp_bldg DESC, p.exp_pop DESC
                """
            ),
            {
                "region_code": region_code,
                "land_scope": land_scope,
                "want_geojson": format == "geojson",
            },
        )
        .mappings()
        .all()
    )

    if format == "geojson":
        features = [
            {
                "type": "Feature",
                "id": str(r["id"]),
                "properties": {
                    "admin_area_id": str(r["id"]),
                    "code": r["code"],
                    "village_name": r["village_name"],
                    "district_name": r["district_name"],
                    "exposed_buildings": int(round(float(r["exp_bldg"]))),
                    "exposed_building_area_m2": round(float(r["exp_barea"]), 1),
                    "exposed_population": round(float(r["exp_pop"]), 1),
                    "exposed_facilities": int(round(float(r["exp_fac"]))),
                    "exposure_band": _classify_building_exposure_band(float(r["exp_bldg"])),
                    "land_scope": land_scope,
                    "note": "Estimasi non-resmi (Open Buildings v3, WorldPop 100 m, OSM)",
                },
                "geometry": json.loads(r["geom_json"]),
            }
            for r in rows
            if r["geom_json"]
        ]
        return {"type": "FeatureCollection", "features": features}

    return {
        "data": [
            {
                "admin_area_id": str(r["id"]),
                "code": r["code"],
                "village_name": r["village_name"],
                "district_name": r["district_name"],
                "exposed_buildings": int(round(float(r["exp_bldg"]))),
                "exposed_building_area_m2": round(float(r["exp_barea"]), 1),
                "exposed_population": round(float(r["exp_pop"]), 1),
                "exposed_facilities": int(round(float(r["exp_fac"]))),
                "exposure_band": _classify_building_exposure_band(float(r["exp_bldg"])),
            }
            for r in rows
        ]
    }


@router.get("/tiles/buildings/{z}/{x}/{y}.pbf")
def get_buildings_mvt_tile(
    z: int,
    x: int,
    y: int,
    request: Request,
    _principal: AuthenticatedPrincipal | None = Depends(require_internal_read_access),
    db: Session = Depends(get_db),
) -> Response:
    """Serve PostGIS ST_AsMVT vector tiles of Google Open Buildings v3 with hotspot flags."""
    if z < 13 or z > 20 or x < 0 or y < 0 or x >= (1 << z) or y >= (1 << z):
        return Response(status_code=204)

    region_code = request.app.state.region_config.code
    tile_bytes = db.execute(
        text(
            """
            WITH bounds AS (
                SELECT ST_TileEnvelope(:z, :x, :y) AS env_3857
            ),
            mvt_geom AS (
                SELECT
                    b.id,
                    ROUND(COALESCE(b.area_m2, 0)::numeric, 1)::double precision AS area_m2,
                    ROUND(COALESCE(b.confidence, 0)::numeric, 2)::double precision AS confidence,
                    b.in_active_hotspot,
                    4.5::double precision AS height_m,
                    ST_AsMVTGeom(
                        ST_Transform(b.geom, 3857),
                        bounds.env_3857,
                        4096,
                        64,
                        true
                    ) AS geom
                FROM public.buildings b
                JOIN public.regions r ON r.id = b.region_id
                CROSS JOIN bounds
                WHERE r.code = :region_code
                  AND ST_Transform(b.geom, 3857) && bounds.env_3857
                LIMIT 15000
            )
            SELECT ST_AsMVT(mvt_geom, 'buildings', 4096, 'geom', 'id')
            FROM mvt_geom
            WHERE geom IS NOT NULL
            """
        ),
        {"z": z, "x": x, "y": y, "region_code": region_code},
    ).scalar_one_or_none()

    if not tile_bytes:
        return Response(status_code=204)

    return Response(
        content=bytes(tile_bytes),
        media_type=_MVT_CONTENT_TYPE,
        headers={"Cache-Control": "public, max-age=120"},
    )
