"""Unit and security tests for the custom allowlisted TiTiler service (ADR-007)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from tiler.config import TilerSettings
from tiler.main import create_app
from tiler.resolver import AssetAllowlistResolver, AssetNotAllowedError, TilerDbHealth


class _StubResolver(AssetAllowlistResolver):
    """In-memory stub resolver for deterministic unit tests."""

    def __init__(
        self,
        storage_root: Path,
        allowed: dict[UUID, str] | None = None,
        db_ok: bool = True,
    ) -> None:
        super().__init__(engine=MagicMock(), storage_root=storage_root)
        self._allowed = allowed or {}
        self._db_ok = db_ok

    def check_db_health(self) -> TilerDbHealth:
        if not self._db_ok:
            raise RuntimeError("db unavailable")
        return TilerDbHealth(status="ok", catalog_tables_ready=False)

    def resolve_asset_path(self, asset_id: UUID) -> str:
        uri = self._allowed.get(asset_id)
        if not uri:
            raise AssetNotAllowedError(f"Asset {asset_id} is not registered.")
        return str(self.resolve_safe_local_uri(uri))


def _make_settings(storage_root: Path) -> TilerSettings:
    return TilerSettings(
        app_env="local",
        log_level="INFO",
        log_format="json",
        tiler_database_url="postgresql+psycopg://fip_tiler:test@127.0.0.1:5432/fip_test",
        storage_backend="filesystem",
        storage_local_root=storage_root,
    )


def test_tiler_settings_fail_fast_missing_db_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TILER_DATABASE_URL", raising=False)
    with pytest.raises(ValidationError):
        TilerSettings()


def test_tiler_health_and_readiness_ok(tmp_path: Path) -> None:
    resolver = _StubResolver(storage_root=tmp_path)
    app = create_app(settings=_make_settings(tmp_path), resolver=resolver)

    with TestClient(app) as client:
        liveness = client.get("/health")
        assert liveness.status_code == 200
        assert liveness.json()["data"]["status"] == "ok"

        ready = client.get("/health/ready")
        assert ready.status_code == 200
        assert ready.json()["data"]["status"] == "ready"
        assert ready.json()["data"]["checks"]["database"]["status"] == "ok"
        assert ready.json()["data"]["checks"]["storage"]["status"] == "ok"


def test_tiler_readiness_returns_503_when_db_fails(tmp_path: Path) -> None:
    resolver = _StubResolver(storage_root=tmp_path, db_ok=False)
    app = create_app(settings=_make_settings(tmp_path), resolver=resolver)

    with TestClient(app) as client:
        ready = client.get("/health/ready")
        assert ready.status_code == 503
        assert ready.headers["content-type"].startswith("application/problem+json")
        assert ready.json()["checks"]["database"]["status"] == "error"


def test_tiler_does_not_expose_arbitrary_url_query_param(tmp_path: Path) -> None:
    resolver = _StubResolver(storage_root=tmp_path)
    app = create_app(settings=_make_settings(tmp_path), resolver=resolver)

    with TestClient(app) as client:
        schema = client.get("/openapi.json").json()
        for path, methods in schema["paths"].items():
            for method_spec in methods.values():
                for param in method_spec.get("parameters", []):
                    assert not (param.get("in") == "query" and param.get("name") == "url"), (
                        f"Arbitrary ?url= query parameter leaked on {path}"
                    )

        # Calling generic /cog/info?url=... must not exist
        resp = client.get("/cog/info", params={"url": "http://169.254.169.254/latest/meta-data"})
        assert resp.status_code == 404


def test_tiler_rejects_unregistered_and_non_uuid_asset_ids(tmp_path: Path) -> None:
    resolver = _StubResolver(storage_root=tmp_path)
    app = create_app(settings=_make_settings(tmp_path), resolver=resolver)

    with TestClient(app) as client:
        unknown = client.get(f"/tiles/assets/{uuid4()}/info")
        assert unknown.status_code == 404

        ssrf_attempt = client.get("/tiles/assets/http:%2F%2F169.254.169.254/info")
        assert ssrf_attempt.status_code in (404, 422)


def test_resolver_blocks_ssrf_and_path_traversal(tmp_path: Path) -> None:
    resolver = AssetAllowlistResolver(engine=MagicMock(), storage_root=tmp_path)
    with pytest.raises(AssetNotAllowedError, match="file:///"):
        resolver.resolve_safe_local_uri("https://evil.example/cog.tif")
    with pytest.raises(AssetNotAllowedError, match="traversal"):
        resolver.resolve_safe_local_uri("file:///../../etc/passwd")
    with pytest.raises(AssetNotAllowedError, match="missing"):
        resolver.resolve_safe_local_uri("file:///local/missing.tif")


def test_resolver_caches_allowed_asset_lookups_within_ttl(tmp_path: Path) -> None:
    cog_file = tmp_path / "local" / "dem.tif"
    cog_file.parent.mkdir(parents=True, exist_ok=True)
    cog_file.write_bytes(b"fake-cog")

    mock_conn = MagicMock()
    mock_conn.execute.return_value.scalar_one_or_none.return_value = "file:///local/dem.tif"
    mock_engine = MagicMock()
    mock_engine.connect.return_value.__enter__.return_value = mock_conn

    resolver = AssetAllowlistResolver(
        engine=mock_engine,
        storage_root=tmp_path,
        cache_ttl_seconds=30.0,
    )
    asset_id = uuid4()
    first = resolver.resolve_asset_path(asset_id)
    second = resolver.resolve_asset_path(asset_id)
    third = resolver.resolve_asset_path(asset_id)

    assert first == second == third == str(cog_file.resolve())
    assert mock_engine.connect.call_count == 1
