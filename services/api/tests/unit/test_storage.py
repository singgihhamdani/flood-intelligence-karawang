"""Unit tests for filesystem storage backend (ADR-036)."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.storage.filesystem import FilesystemStorageBackend


def test_filesystem_storage_health_ok(tmp_path: Path) -> None:
    backend = FilesystemStorageBackend(tmp_path)
    health = backend.check_health()
    assert health.status == "ok"
    assert health.backend == "filesystem"
    assert health.writable is True


def test_filesystem_storage_health_missing_dir(tmp_path: Path) -> None:
    backend = FilesystemStorageBackend(tmp_path / "does_not_exist")
    health = backend.check_health()
    assert health.status == "error"
    assert health.writable is False


def test_filesystem_storage_roundtrip(tmp_path: Path) -> None:
    backend = FilesystemStorageBackend(tmp_path)
    uri = backend.put_bytes("local/dem/v1/karawang.tif", b"fake-cog-bytes")
    assert uri == "file:///local/dem/v1/karawang.tif"
    assert backend.exists(uri) is True
    resolved = backend.resolve_local_path(uri)
    assert resolved.read_bytes() == b"fake-cog-bytes"


def test_filesystem_storage_blocks_path_traversal(tmp_path: Path) -> None:
    backend = FilesystemStorageBackend(tmp_path)
    with pytest.raises(ValueError, match="Unsafe storage key"):
        backend.put_bytes("../../outside.txt", b"nope")
    with pytest.raises(ValueError, match="Unsafe storage key"):
        backend.resolve_local_path("file:///../outside.txt")
    with pytest.raises(ValueError, match="Unsupported storage URI"):
        backend.resolve_local_path("s3://bucket/key.tif")
