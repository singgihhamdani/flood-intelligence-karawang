"""FastAPI application factory (ARCHITECTURE.md §6 & §11)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.engine import Engine

from app.api.v1.router import api_v1_router
from app.core.config import Settings, get_settings
from app.core.database import create_db_engine, create_session_factory
from app.core.errors import register_exception_handlers
from app.core.logging import RequestContextMiddleware, configure_logging
from app.core.region_config import RegionConfig, load_region_config
from app.storage.base import StorageBackend
from app.storage.filesystem import FilesystemStorageBackend


def _build_storage(settings: Settings) -> StorageBackend:
    if settings.storage_backend == "filesystem":
        return FilesystemStorageBackend(settings.storage_local_root)
    raise NotImplementedError(
        "S3 storage backend will be enabled in MVP (prototype uses filesystem per ADR-036)."
    )


def create_app(
    *,
    settings: Settings | None = None,
    db_engine: Engine | None = None,
    storage: StorageBackend | None = None,
    region_config: RegionConfig | None = None,
) -> FastAPI:
    """Create and configure the FastAPI application with fail-fast startup checks."""
    resolved_settings = settings or get_settings()
    configure_logging(
        log_level=resolved_settings.log_level,
        log_format=resolved_settings.log_format,
    )
    logger = structlog.get_logger("app.main")

    # Fail-fast validation of region config and storage backend before serving requests.
    resolved_region = region_config or load_region_config(
        resolved_settings.region_config_dir,
        resolved_settings.default_region_code,
    )
    resolved_storage = storage or _build_storage(resolved_settings)
    owns_engine = db_engine is None
    resolved_engine = db_engine or create_db_engine(resolved_settings.database_url)
    session_factory = create_session_factory(resolved_engine)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        logger.info(
            "api_startup",
            env=resolved_settings.app_env,
            region_code=resolved_region.code,
            metric_epsg=resolved_region.metric_epsg,
            storage_backend=resolved_settings.storage_backend,
        )
        yield
        if owns_engine:
            resolved_engine.dispose()
        logger.info("api_shutdown")

    docs_url = "/api/v1/docs" if resolved_settings.app_env != "production" else None
    redoc_url = "/api/v1/redoc" if resolved_settings.app_env != "production" else None
    openapi_url = "/api/v1/openapi.json" if resolved_settings.app_env != "production" else None

    app = FastAPI(
        title=resolved_settings.app_name,
        version=resolved_settings.app_version,
        docs_url=docs_url,
        redoc_url=redoc_url,
        openapi_url=openapi_url,
        lifespan=lifespan,
    )

    app.state.settings = resolved_settings
    app.state.db_engine = resolved_engine
    app.state.session_factory = session_factory
    app.state.storage = resolved_storage
    app.state.region_config = resolved_region

    if resolved_settings.cors_allowed_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=resolved_settings.cors_allowed_origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    app.add_middleware(RequestContextMiddleware)
    register_exception_handlers(app)
    app.include_router(api_v1_router)

    return app


def get_app() -> FastAPI:
    """ASGI factory entry point for uvicorn (--factory)."""
    return create_app()
