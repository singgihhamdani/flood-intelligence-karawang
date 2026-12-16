"""Custom allowlisted TiTiler FastAPI application (ADR-007).

Exposes COG tile endpoints ONLY for registered `data_assets` UUIDs resolved from PostGIS.
Generic `?url=` parameters are deliberately NOT exposed to eliminate SSRF risks.
"""

from __future__ import annotations

import logging
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import asdict
from typing import Literal
from uuid import UUID

import structlog
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from rio_tiler.errors import TileOutsideBounds
from sqlalchemy.engine import Engine
from titiler.core.errors import DEFAULT_STATUS_CODES, add_exception_handlers
from titiler.core.factory import TilerFactory

from tiler.config import TilerSettings, get_tiler_settings
from tiler.reader import FiniteMaskReader
from tiler.resolver import AssetAllowlistResolver, AssetNotAllowedError, create_tiler_engine
from tiler.terrain import render_terrarium_tile_png


def _configure_logging(
    log_level: str = "INFO",
    log_format: Literal["json", "console"] = "json",
) -> None:
    shared_processors: list[structlog.types.Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
    ]
    renderer: structlog.types.Processor = (
        structlog.dev.ConsoleRenderer()
        if log_format == "console"
        else structlog.processors.JSONRenderer()
    )
    structlog.configure(
        processors=[
            *shared_processors,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )
    formatter = structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=shared_processors,
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            structlog.processors.format_exc_info,
            renderer,
        ],
    )
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(getattr(logging, log_level.upper(), logging.INFO))


def _resolve_allowed_asset(request: Request, asset_id: UUID) -> str:
    """FastAPI path dependency replacing TiTiler's arbitrary `?url=` parameter."""
    resolver: AssetAllowlistResolver = request.app.state.resolver
    try:
        return resolver.resolve_asset_path(asset_id)
    except AssetNotAllowedError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


def create_app(
    *,
    settings: TilerSettings | None = None,
    db_engine: Engine | None = None,
    resolver: AssetAllowlistResolver | None = None,
) -> FastAPI:
    """Build the allowlisted TiTiler ASGI application."""
    resolved_settings = settings or get_tiler_settings()
    _configure_logging(
        log_level=resolved_settings.log_level,
        log_format=resolved_settings.log_format,
    )
    logger = structlog.get_logger("tiler.main")

    owns_engine = db_engine is None and resolver is None
    resolved_engine = db_engine or create_tiler_engine(resolved_settings.tiler_database_url)
    resolved_resolver = resolver or AssetAllowlistResolver(
        engine=resolved_engine,
        storage_root=resolved_settings.storage_local_root,
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        logger.info(
            "tiler_startup",
            env=resolved_settings.app_env,
            storage_backend=resolved_settings.storage_backend,
            storage_root=str(resolved_settings.storage_local_root),
        )
        yield
        if owns_engine:
            resolved_engine.dispose()
        logger.info("tiler_shutdown")

    docs_url = "/docs" if resolved_settings.app_env != "production" else None
    openapi_url = "/openapi.json" if resolved_settings.app_env != "production" else None

    app = FastAPI(
        title=resolved_settings.app_name,
        version=resolved_settings.app_version,
        docs_url=docs_url,
        openapi_url=openapi_url,
        lifespan=lifespan,
    )
    app.state.settings = resolved_settings
    app.state.resolver = resolved_resolver

    add_exception_handlers(app, DEFAULT_STATUS_CODES)

    @app.exception_handler(TileOutsideBounds)
    async def _handle_tile_outside_bounds(_request: Request, _exc: TileOutsideBounds) -> Response:
        # MapLibre treats HTTP 204 as a normal empty tile without logging 404 console errors.
        return Response(status_code=204, headers={"Cache-Control": "public, max-age=86400"})

    cog_factory = TilerFactory(
        reader=FiniteMaskReader,
        router_prefix="/tiles/assets/{asset_id}",
        path_dependency=_resolve_allowed_asset,
        add_preview=False,
        add_part=False,
        add_viewer=False,
    )
    app.include_router(
        cog_factory.router,
        prefix="/tiles/assets/{asset_id}",
        tags=["raster-tiles"],
    )

    @app.get(
        "/tiles/assets/{asset_id}/terrain/{z}/{x}/{y}.png",
        tags=["terrain-tiles"],
        response_class=Response,
    )
    def terrain_rgb_tile(
        z: int,
        x: int,
        y: int,
        cog_path: str = Depends(_resolve_allowed_asset),
    ) -> Response:
        """Serve allowlisted DEM COG tiles encoded as MapLibre Terrarium Terrain-RGB PNG."""
        if z < 0 or z > 18:
            raise HTTPException(status_code=400, detail="Zoom level z must be between 0 and 18.")
        max_coord = (1 << z) - 1
        if x < 0 or x > max_coord or y < 0 or y > max_coord:
            raise HTTPException(status_code=400, detail="Tile coordinates (x, y) out of range.")

        png_bytes = render_terrarium_tile_png(cog_path, z=z, x=x, y=y, tilesize=256)
        return Response(
            content=png_bytes,
            media_type="image/png",
            headers={"Cache-Control": "public, max-age=86400"},
        )

    @app.get("/health", tags=["health"])
    def health() -> dict[str, object]:
        return {
            "data": {
                "status": "ok",
                "service": "tiler",
                "version": resolved_settings.app_version,
                "env": resolved_settings.app_env,
            }
        }

    @app.get("/health/ready", tags=["health"])
    def health_ready() -> JSONResponse:
        checks: dict[str, object] = {}
        is_ready = True

        try:
            db_health = resolved_resolver.check_db_health()
            checks["database"] = asdict(db_health)
            if db_health.status != "ok":
                is_ready = False
        except Exception as exc:
            is_ready = False
            logger.warning("tiler_db_readiness_failed", error=str(exc))
            checks["database"] = {
                "status": "error",
                "error": "Read-only database connection check failed.",
            }

        storage_health = resolved_resolver.check_storage_health()
        checks["storage"] = storage_health
        if storage_health["status"] != "ok":
            is_ready = False

        if not is_ready:
            return JSONResponse(
                status_code=503,
                media_type="application/problem+json",
                content={
                    "type": "https://flood-intelligence.local/problems/tiler-not-ready",
                    "title": "Service Unavailable",
                    "status": 503,
                    "detail": "One or more tiler readiness checks failed.",
                    "instance": "/health/ready",
                    "checks": checks,
                },
            )

        return JSONResponse(
            status_code=200,
            content={
                "data": {
                    "status": "ready",
                    "service": "tiler",
                    "checks": checks,
                }
            },
        )

    return app
