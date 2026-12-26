"""Top-level /api/v1 router aggregation."""

from fastapi import APIRouter

from app.api.v1.health import router as health_router
from app.modules.areas.router import router as areas_router
from app.modules.audit.router import router as audit_router
from app.modules.auth.router import router as auth_router
from app.modules.auth.users_router import router as users_router
from app.modules.catalog.datasets_router import router as datasets_router
from app.modules.catalog.router import router as layers_router
from app.modules.events.router import router as events_router
from app.modules.exports.router import router as exports_router
from app.modules.exposure.router import router as exposure_router
from app.modules.hotspots.router import router as hotspots_router
from app.modules.hydrology.router import router as hydrology_router
from app.modules.jobs.router import router as jobs_router
from app.modules.overview.router import router as overview_router
from app.modules.rainfall.router import router as rainfall_router
from app.modules.reference.router import router as reference_router
from app.modules.regions.router import router as regions_router
from app.modules.scenarios.router import router as scenarios_router

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(health_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(users_router)
api_v1_router.include_router(audit_router)
api_v1_router.include_router(exports_router)
api_v1_router.include_router(regions_router)
api_v1_router.include_router(areas_router)
api_v1_router.include_router(hydrology_router)
api_v1_router.include_router(reference_router)
api_v1_router.include_router(datasets_router)
api_v1_router.include_router(jobs_router)
api_v1_router.include_router(overview_router)
api_v1_router.include_router(layers_router)
api_v1_router.include_router(rainfall_router)
api_v1_router.include_router(events_router)
api_v1_router.include_router(hotspots_router)
api_v1_router.include_router(exposure_router)
api_v1_router.include_router(scenarios_router)
