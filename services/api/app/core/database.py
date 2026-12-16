"""Synchronous SQLAlchemy 2 + psycopg 3 database setup and readiness probe (ADR-002)."""

from __future__ import annotations

from collections.abc import Generator
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from fastapi import Request
from sqlalchemy import MetaData, create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.types import UserDefinedType

# Constraint naming conventions for stable Alembic autogeneration (DATABASE_DESIGN.md §6)
NAMING_CONVENTION: dict[str, str] = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

REQUIRED_EXTENSIONS: tuple[str, ...] = ("postgis", "citext", "pg_trgm")


class CitextType(UserDefinedType[str]):
    """PostgreSQL case-insensitive text (`citext`) column type."""

    cache_ok = True

    def get_col_spec(self, **_kw: Any) -> str:
        return "CITEXT"


def utc_now() -> datetime:
    """Return current timezone-aware UTC timestamp (ADR-013)."""
    return datetime.now(UTC)


class Base(DeclarativeBase):
    """Shared SQLAlchemy declarative base for all domain ORM models."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


@dataclass(frozen=True)
class DatabaseHealth:
    """Readiness check payload for PostgreSQL and PostGIS."""

    status: str
    postgres_version: str
    postgis_version: str
    extensions: list[str]
    missing_extensions: list[str]


def create_db_engine(database_url: str) -> Engine:
    """Build a synchronous SQLAlchemy engine configured with pool_pre_ping."""
    return create_engine(
        database_url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        future=True,
    )


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Build a synchronous SQLAlchemy sessionmaker bound to the engine."""
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db_session(session_factory: sessionmaker[Session]) -> Generator[Session, None, None]:
    """Yield a database session and close it deterministically."""
    session = session_factory()
    try:
        yield session
    finally:
        session.close()


def get_db(request: Request) -> Generator[Session, None, None]:
    """FastAPI dependency yielding a synchronous SQLAlchemy Session from app state."""
    session_factory: sessionmaker[Session] = request.app.state.session_factory
    yield from get_db_session(session_factory)


def check_database_readiness(engine: Engine) -> DatabaseHealth:
    """Verify PostgreSQL connectivity, PostGIS availability, and required extensions."""
    with engine.connect() as conn:
        pg_version = str(conn.execute(text("SELECT version()")).scalar_one())
        rows = conn.execute(text("SELECT extname FROM pg_extension ORDER BY extname")).all()
        installed: list[str] = [str(row[0]) for row in rows]

        missing = [ext for ext in REQUIRED_EXTENSIONS if ext not in installed]
        postgis_version = ""
        if "postgis" in installed:
            postgis_version = str(conn.execute(text("SELECT PostGIS_Full_Version()")).scalar_one())

        status = "ok" if not missing and bool(postgis_version) else "degraded"
        return DatabaseHealth(
            status=status,
            postgres_version=pg_version,
            postgis_version=postgis_version,
            extensions=[ext for ext in installed if ext in REQUIRED_EXTENSIONS],
            missing_extensions=missing,
        )
