"""Database-backed asset allowlist resolver for TiTiler (ADR-007).

Resolves registered UUID asset IDs from PostGIS (`data_assets`) to safe local COG paths.
Arbitrary URLs or paths outside `STORAGE_LOCAL_ROOT` are strictly rejected to prevent SSRF.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from threading import Lock
from time import monotonic
from uuid import UUID

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import ProgrammingError

_UNDEFINED_TABLE_SQLSTATE = "42P01"


@dataclass(frozen=True)
class TilerDbHealth:
    """Readiness check status for the tiler's read-only DB connection."""

    status: str
    catalog_tables_ready: bool


class AssetNotAllowedError(Exception):
    """Raised when an asset ID is not registered, not available, or not a valid COG."""


class AssetAllowlistResolver:
    """Resolve allowlisted COG assets using the read-only `fip_tiler` DB role."""

    def __init__(
        self,
        engine: Engine,
        storage_root: Path,
        *,
        cache_ttl_seconds: float = 30.0,
    ) -> None:
        self._engine = engine
        self._storage_root = storage_root.resolve()
        self._cache_ttl_seconds = max(0.0, cache_ttl_seconds)
        self._cache: dict[UUID, tuple[str, float]] = {}
        self._cache_lock = Lock()

    @property
    def storage_root(self) -> Path:
        return self._storage_root

    def check_db_health(self) -> TilerDbHealth:
        with self._engine.connect() as conn:
            conn.execute(text("SELECT 1")).scalar_one()
            has_table = bool(
                conn.execute(
                    text("SELECT to_regclass('public.data_assets') IS NOT NULL")
                ).scalar_one()
            )
        return TilerDbHealth(status="ok", catalog_tables_ready=has_table)

    def check_storage_health(self) -> dict[str, object]:
        exists = self._storage_root.exists() and self._storage_root.is_dir()
        return {
            "status": "ok" if exists else "error",
            "backend": "filesystem",
            "location": str(self._storage_root),
            "read_only": True,
        }

    def resolve_safe_local_uri(self, storage_uri: str) -> Path:
        prefix = "file:///"
        if not storage_uri.startswith(prefix):
            raise AssetNotAllowedError("Only local file:/// COG assets are enabled in prototype.")
        raw_rel = storage_uri[len(prefix) :].strip().lstrip("/")
        if not raw_rel:
            raise AssetNotAllowedError("Empty asset storage path.")
        posix_rel = PurePosixPath(raw_rel)
        if posix_rel.is_absolute() or ".." in posix_rel.parts:
            raise AssetNotAllowedError("Asset storage path traversal rejected.")
        resolved = (self._storage_root / Path(*posix_rel.parts)).resolve()
        if not resolved.is_relative_to(self._storage_root):
            raise AssetNotAllowedError("Resolved asset escapes storage root.")
        if not resolved.is_file():
            raise AssetNotAllowedError("Registered COG asset file is missing on storage.")
        return resolved

    def resolve_asset_path(self, asset_id: UUID) -> str:
        """Resolve an allowlisted `data_assets.id` to a verified local COG path.

        Valid resolutions are cached briefly in memory (default 30 s) so 3D + raster tile
        bursts (40-80 parallel requests) do not saturate the read-only DB pool. Unregistered
        or unavailable asset IDs are never cached.
        """
        now = monotonic()
        if self._cache_ttl_seconds > 0:
            with self._cache_lock:
                cached = self._cache.get(asset_id)
                if cached is not None and cached[1] > now:
                    return cached[0]

        query = text(
            """
            SELECT storage_uri
            FROM public.data_assets
            WHERE id = :asset_id
              AND asset_type = 'cog'
              AND status = 'available'
            LIMIT 1
            """
        )
        try:
            with self._engine.connect() as conn:
                storage_uri = conn.execute(query, {"asset_id": str(asset_id)}).scalar_one_or_none()
        except ProgrammingError as exc:
            orig = getattr(exc, "orig", None)
            sqlstate = getattr(orig, "sqlstate", None)
            if sqlstate == _UNDEFINED_TABLE_SQLSTATE:
                raise AssetNotAllowedError(
                    "Catalog tables are not yet initialized; no assets are registered."
                ) from exc
            raise

        if not storage_uri:
            raise AssetNotAllowedError(f"Asset {asset_id} is not registered or not available.")

        safe_path = str(self.resolve_safe_local_uri(str(storage_uri)))
        if self._cache_ttl_seconds > 0:
            with self._cache_lock:
                self._cache[asset_id] = (safe_path, now + self._cache_ttl_seconds)
        return safe_path


def create_tiler_engine(database_url: str) -> Engine:
    """Create a read-only SQLAlchemy pool sized for burst tile workloads."""
    return create_engine(
        database_url,
        pool_pre_ping=True,
        pool_size=6,
        max_overflow=10,
        pool_timeout=15,
        future=True,
    )
