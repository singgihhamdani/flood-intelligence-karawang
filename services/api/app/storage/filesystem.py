"""Local filesystem storage backend using file:// URIs (ADR-036)."""

from __future__ import annotations

import shutil
from pathlib import Path, PurePosixPath

from app.storage.base import StorageHealth


class FilesystemStorageBackend:
    """Filesystem storage backend confined strictly within a configured root directory."""

    def __init__(self, root_dir: Path) -> None:
        self._root = root_dir.resolve()

    @property
    def root(self) -> Path:
        return self._root

    def _safe_key_path(self, relative_key: str) -> Path:
        cleaned = relative_key.strip().lstrip("/")
        if not cleaned:
            raise ValueError("Storage key must not be empty")
        posix_key = PurePosixPath(cleaned)
        if posix_key.is_absolute() or ".." in posix_key.parts:
            raise ValueError(f"Unsafe storage key: {relative_key!r}")
        target = (self._root / Path(*posix_key.parts)).resolve()
        if not target.is_relative_to(self._root):
            raise ValueError(f"Storage key escapes root directory: {relative_key!r}")
        return target

    def check_health(self) -> StorageHealth:
        if not self._root.exists() or not self._root.is_dir():
            return StorageHealth(
                status="error",
                backend="filesystem",
                location=str(self._root),
                writable=False,
            )

        probe_file = self._root / ".fip_healthcheck"
        try:
            probe_file.write_text("ok", encoding="utf-8")
            probe_file.unlink(missing_ok=True)
            writable = True
        except OSError:
            writable = False

        return StorageHealth(
            status="ok" if writable else "error",
            backend="filesystem",
            location=str(self._root),
            writable=writable,
        )

    def put_bytes(self, relative_key: str, content: bytes) -> str:
        target = self._safe_key_path(relative_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        rel_posix = target.relative_to(self._root).as_posix()
        return f"file:///{rel_posix}"

    def put_file(self, relative_key: str, source_path: Path) -> str:
        target = self._safe_key_path(relative_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source_path, target)
        rel_posix = target.relative_to(self._root).as_posix()
        return f"file:///{rel_posix}"

    def resolve_local_path(self, storage_uri: str) -> Path:
        prefix = "file:///"
        if not storage_uri.startswith(prefix):
            raise ValueError(f"Unsupported storage URI scheme: {storage_uri!r}")
        rel_key = storage_uri[len(prefix) :]
        return self._safe_key_path(rel_key)

    def exists(self, storage_uri: str) -> bool:
        try:
            return self.resolve_local_path(storage_uri).is_file()
        except ValueError:
            return False
