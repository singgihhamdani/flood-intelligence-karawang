"""Router for active region configuration (/api/v1/regions/current), DB-backed with fallback."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.database import get_db
from app.core.region_config import RegionConfig, RegionViewConfig
from app.core.responses import ApiResponse
from app.modules.auth.dependencies import require_internal_read_access
from app.modules.auth.service import AuthenticatedPrincipal
from app.modules.regions.schemas import RegionCurrentOut

router = APIRouter(prefix="/regions", tags=["regions"])


@router.get("/current", response_model=ApiResponse[RegionCurrentOut])
def get_current_region(
    request: Request,
    _principal: AuthenticatedPrincipal | None = Depends(require_internal_read_access),
    db: Session = Depends(get_db),
) -> ApiResponse[RegionCurrentOut]:
    """Return active region configuration from PostGIS `regions`, falling back to JSON config."""
    fallback: RegionConfig = request.app.state.region_config
    settings: Settings = request.app.state.settings

    default_view = fallback.default_view
    hydro_view = fallback.hydro_view
    region_name = fallback.name
    region_province = fallback.province
    metric_epsg = fallback.metric_epsg
    metric_crs_name = fallback.metric_crs_name
    timezone = fallback.timezone
    admin_hierarchy = fallback.admin_hierarchy
    region_settings = dict(fallback.settings)
    terrain_tile_url: str | None = None

    if isinstance(request.app.state.db_engine, Engine):
        try:
            row = (
                db.execute(
                    text(
                        """
                        SELECT
                            code, name, province, metric_epsg, timezone, settings,
                            ST_XMin(default_view) AS dv_min_lon,
                            ST_YMin(default_view) AS dv_min_lat,
                            ST_XMax(default_view) AS dv_max_lon,
                            ST_YMax(default_view) AS dv_max_lat,
                            ST_XMin(hydro_view) AS hv_min_lon,
                            ST_YMin(hydro_view) AS hv_min_lat,
                            ST_XMax(hydro_view) AS hv_max_lon,
                            ST_YMax(hydro_view) AS hv_max_lat
                        FROM public.regions
                        WHERE code = :code AND is_active = true
                        LIMIT 1
                        """
                    ),
                    {"code": settings.default_region_code},
                )
                .mappings()
                .first()
            )
            if row is not None:
                region_name = str(row["name"])
                region_province = str(row["province"] or fallback.province)
                metric_epsg = int(row["metric_epsg"])
                timezone = str(row["timezone"])
                db_settings = dict(row["settings"] or {})
                region_settings.update(db_settings)
                metric_crs_name = str(db_settings.get("metric_crs_name", metric_crs_name))
                raw_hier = db_settings.get("admin_hierarchy")
                if isinstance(raw_hier, list) and raw_hier:
                    admin_hierarchy = [str(v) for v in raw_hier]

                if row["dv_min_lon"] is not None:
                    bbox = (
                        round(float(row["dv_min_lon"]), 6),
                        round(float(row["dv_min_lat"]), 6),
                        round(float(row["dv_max_lon"]), 6),
                        round(float(row["dv_max_lat"]), 6),
                    )
                    center = (
                        round((bbox[0] + bbox[2]) / 2.0, 6),
                        round((bbox[1] + bbox[3]) / 2.0, 6),
                    )
                    default_view = RegionViewConfig(
                        bbox=bbox,
                        center=center,
                        zoom=fallback.default_view.zoom,
                        is_approximate=bool(db_settings.get("default_view_is_approximate", True)),
                        note=str(db_settings.get("default_view_note", fallback.default_view.note)),
                    )

                if row["hv_min_lon"] is not None:
                    h_bbox = (
                        round(float(row["hv_min_lon"]), 6),
                        round(float(row["hv_min_lat"]), 6),
                        round(float(row["hv_max_lon"]), 6),
                        round(float(row["hv_max_lat"]), 6),
                    )
                    h_center = (
                        round((h_bbox[0] + h_bbox[2]) / 2.0, 6),
                        round((h_bbox[1] + h_bbox[3]) / 2.0, 6),
                    )
                    hydro_view = RegionViewConfig(
                        bbox=h_bbox,
                        center=h_center,
                        zoom=fallback.hydro_view.zoom,
                        is_approximate=bool(db_settings.get("hydro_view_is_approximate", True)),
                        note=str(db_settings.get("hydro_view_note", fallback.hydro_view.note)),
                    )

            dem_asset_id = db.execute(
                text(
                    """
                    SELECT current_asset_id
                    FROM public.map_layers
                    WHERE slug = 'karawang-dem-glo30'
                      AND status IN ('available', 'stale')
                      AND current_asset_id IS NOT NULL
                    LIMIT 1
                    """
                )
            ).scalar_one_or_none()
            if dem_asset_id is not None:
                terrain_tile_url = f"/tiles/assets/{dem_asset_id}/terrain/{{z}}/{{x}}/{{y}}.png"
        except SQLAlchemyError:
            db.rollback()

    disclaimer = str(
        region_settings.get(
            "prototype_disclaimer",
            "Prototype — sebagian data bersumber publik non-resmi; bukan peringatan resmi.",
        )
    )
    return ApiResponse(
        data=RegionCurrentOut(
            code=fallback.code,
            name=region_name,
            province=region_province,
            metric_epsg=metric_epsg,
            metric_crs_name=metric_crs_name,
            timezone=timezone,
            admin_hierarchy=admin_hierarchy,
            default_view=default_view,
            hydro_view=hydro_view,
            prototype_mode=settings.app_env != "production",
            prototype_disclaimer=disclaimer,
            terrain_tile_url=terrain_tile_url,
            settings=region_settings,
        )
    )
