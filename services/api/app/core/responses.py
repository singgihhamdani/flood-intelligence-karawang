"""Standard API response envelopes matching ADR-018."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ApiResponse[T](BaseModel):
    """Standard single-resource response envelope: {"data": ...}."""

    data: T


class PaginationMeta(BaseModel):
    """Pagination metadata for list endpoints (default limit=50, max=500)."""

    total: int = Field(ge=0)
    limit: int = Field(ge=1, le=500)
    offset: int = Field(ge=0)


class PaginatedResponse[T](BaseModel):
    """Standard collection response envelope: {"data": [...], "meta": {...}}."""

    data: list[T]
    meta: PaginationMeta
