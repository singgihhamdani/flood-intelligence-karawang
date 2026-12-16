"""Storage backend abstraction (filesystem for prototype, S3 for MVP — ADR-036)."""

from app.storage.base import StorageBackend, StorageHealth
from app.storage.filesystem import FilesystemStorageBackend

__all__ = ["FilesystemStorageBackend", "StorageBackend", "StorageHealth"]
