"""Liveness and readiness endpoints (ADR-019, ARCHITECTURE.md §6.3)."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

import structlog
from fastapi import APIRouter, Request
from pydantic import BaseModel
from sqlalchemy.engine import Engine

from app.core.config import Settings
from app.core.database import check_database_readiness
from app.core.errors import AppError
from app.core.region_config import RegionConfig
from app.core.responses import ApiResponse
from app.storage.base import StorageBackend

router = APIRouter(tags=["health"])
logger = structlog.get_logger("app.health")


class LivenessPayload(BaseModel):
    status: str
    service: str
    version: str
    env: str
    region_code: str


class ReadinessPayload(BaseModel):
    status: str
    service: str
    checks: dict[str, Any]


@router.get("/health", response_model=ApiResponse[LivenessPayload])
def liveness(request: Request) -> ApiResponse[LivenessPayload]:
    """Liveness probe — confirms the API process is running."""
    settings: Settings = request.app.state.settings
    return ApiResponse(
        data=LivenessPayload(
            status="ok",
            service="api",
            version=settings.app_version,
            env=settings.app_env,
            region_code=settings.default_region_code,
        )
    )


@router.get("/health/ready", response_model=ApiResponse[ReadinessPayload])
def readiness(request: Request) -> ApiResponse[ReadinessPayload]:
    """Readiness probe — verifies PostgreSQL, PostGIS, storage, and active region config."""
    engine: Engine = request.app.state.db_engine
    storage: StorageBackend = request.app.state.storage
    region_config: RegionConfig = request.app.state.region_config

    checks: dict[str, Any] = {}
    is_ready = True

    try:
        db_health = check_database_readiness(engine)
        checks["database"] = asdict(db_health)
        if db_health.status != "ok":
            is_ready = False
    except Exception as exc:
        is_ready = False
        logger.warning("readiness_database_failed", error=str(exc))
        checks["database"] = {
            "status": "error",
            "error": "Database connection or PostGIS check failed.",
        }

    storage_health = storage.check_health()
    checks["storage"] = asdict(storage_health)
    if storage_health.status != "ok":
        is_ready = False

    checks["region"] = {
        "status": "ok",
        "code": region_config.code,
        "name": region_config.name,
        "metric_epsg": region_config.metric_epsg,
        "timezone": region_config.timezone,
        "default_view_is_approximate": region_config.default_view.is_approximate,
    }

    if not is_ready:
        raise AppError(
            status_code=503,
            title="Service Unavailable",
            detail="One or more readiness checks failed.",
            error_code="service-not-ready",
            extensions={"checks": checks},
        )

    return ApiResponse(
        data=ReadinessPayload(
            status="ready",
            service="api",
            checks=checks,
        )
    )
