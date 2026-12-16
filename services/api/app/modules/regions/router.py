"""Router for active region configuration (/api/v1/regions/current)."""

from __future__ import annotations

from fastapi import APIRouter, Request

from app.core.config import Settings
from app.core.region_config import RegionConfig
from app.core.responses import ApiResponse
from app.modules.regions.schemas import RegionCurrentOut

router = APIRouter(prefix="/regions", tags=["regions"])


@router.get("/current", response_model=ApiResponse[RegionCurrentOut])
def get_current_region(request: Request) -> ApiResponse[RegionCurrentOut]:
    """Return active region configuration (bbox, metric EPSG, timezone, prototype status)."""
    region: RegionConfig = request.app.state.region_config
    settings: Settings = request.app.state.settings
    disclaimer = str(
        region.settings.get(
            "prototype_disclaimer",
            "Prototype — sebagian data bersumber publik non-resmi; bukan peringatan resmi.",
        )
    )
    return ApiResponse(
        data=RegionCurrentOut(
            code=region.code,
            name=region.name,
            province=region.province,
            metric_epsg=region.metric_epsg,
            metric_crs_name=region.metric_crs_name,
            timezone=region.timezone,
            admin_hierarchy=region.admin_hierarchy,
            default_view=region.default_view,
            hydro_view=region.hydro_view,
            prototype_mode=settings.app_env != "production",
            prototype_disclaimer=disclaimer,
            settings=region.settings,
        )
    )
