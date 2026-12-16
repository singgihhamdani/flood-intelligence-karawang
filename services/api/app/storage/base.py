"""Storage backend protocol shared between filesystem (prototype) and S3 (MVP)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class StorageHealth:
    """Health status of the configured storage backend."""

    status: str
    backend: str
    location: str
    writable: bool


class StorageBackend(Protocol):
    """Protocol for object/file storage operations."""

    def check_health(self) -> StorageHealth:
        """Verify storage root availability and write permissions."""
        ...

    def put_bytes(self, relative_key: str, content: bytes) -> str:
        """Write bytes to a relative storage key and return its canonical storage URI."""
        ...

    def put_file(self, relative_key: str, source_path: Path) -> str:
        """Copy a local file into storage under relative_key and return its storage URI."""
        ...

    def resolve_local_path(self, storage_uri: str) -> Path:
        """Resolve a storage URI to a safe local filesystem path."""
        ...

    def exists(self, storage_uri: str) -> bool:
        """Return True if the stored object exists."""
        ...
