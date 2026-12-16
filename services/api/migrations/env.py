"""Alembic migration environment (DATABASE_DESIGN.md §6)."""

from __future__ import annotations

import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool
from sqlalchemy.schema import SchemaItem

from app.core import models_registry as _models_registry  # noqa: F401
from app.core.database import Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

# Internal PostGIS tables/schemas excluded from Alembic autogenerate diffs.
POSTGIS_IGNORED_TABLES: frozenset[str] = frozenset(
    {
        "spatial_ref_sys",
        "geometry_columns",
        "geography_columns",
        "raster_columns",
        "raster_overviews",
    }
)
POSTGIS_IGNORED_SCHEMAS: frozenset[str] = frozenset({"tiger", "tiger_data", "topology"})


def include_object(
    object_: SchemaItem,
    name: str | None,
    type_: str,
    reflected: bool,
    compare_to: SchemaItem | None,
) -> bool:
    """Exclude PostGIS internal tables and schemas from migration autogeneration."""
    del reflected, compare_to
    schema = getattr(object_, "schema", None)
    if schema in POSTGIS_IGNORED_SCHEMAS:
        return False
    return not (type_ == "table" and name in POSTGIS_IGNORED_TABLES)


def _resolve_database_url() -> str:
    url = os.environ.get("DATABASE_MIGRATOR_URL") or os.environ.get("DATABASE_URL")
    if not url:
        configured = config.get_main_option("sqlalchemy.url")
        if configured:
            return configured
        raise RuntimeError(
            "DATABASE_MIGRATOR_URL (or DATABASE_URL) must be set to run Alembic migrations."
        )
    return url


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode."""
    context.configure(
        url=_resolve_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_object=include_object,
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode."""
    section = config.get_section(config.config_ini_section, {})
    section["sqlalchemy.url"] = _resolve_database_url()

    connectable = engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_object=include_object,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
