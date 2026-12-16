"""Top-level /api/v1 router aggregation."""

from fastapi import APIRouter

from app.api.v1.health import router as health_router
from app.modules.catalog.router import router as layers_router
from app.modules.overview.router import router as overview_router
from app.modules.regions.router import router as regions_router

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(health_router)
api_v1_router.include_router(regions_router)
api_v1_router.include_router(overview_router)
api_v1_router.include_router(layers_router)
