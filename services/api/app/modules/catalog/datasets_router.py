"""Endpoints for Data Catalog: /api/v1/datasets, /assets, /quality-checks, and PATCH."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.database import get_db
from app.core.errors import AppError
from app.core.responses import ApiResponse, PaginatedResponse, PaginationMeta
from app.modules.audit.service import record_audit_log
from app.modules.auth.dependencies import (
    require_csrf,
    require_internal_read_access,
    require_permission,
)
from app.modules.auth.permissions import Permission
from app.modules.auth.service import AuthenticatedPrincipal
from app.modules.catalog.models import DataAsset, DataQualityCheck, Dataset

router = APIRouter(prefix="/datasets", tags=["datasets"])


class DataAssetOut(BaseModel):
    id: UUID
    dataset_id: UUID
    version: int
    asset_key: str
    asset_type: str
    storage_uri: str | None = None
    checksum_sha256: str | None = None
    size_bytes: int | None = None
    crs_epsg: int | None = None
    source_crs: str | None = None
    resolution_m: float | None = None
    acquisition_start: datetime | None = None
    acquisition_end: datetime | None = None
    acquired_at: datetime | None = None
    processed_at: datetime | None = None
    produced_by_job_id: UUID | None = None
    parameters: dict[str, Any] | None = None
    raster_metadata: dict[str, Any] | None = None
    status: str
    is_current: bool
    superseded_by_id: UUID | None = None


class DataQualityCheckOut(BaseModel):
    id: UUID
    dataset_id: UUID
    asset_id: UUID | None = None
    job_id: UUID | None = None
    check_type: str
    result: str
    metric_value: float | None = None
    threshold: str | None = None
    details: dict[str, Any] | None = None
    checked_at: datetime


class DatasetSummaryOut(BaseModel):
    id: UUID
    slug: str
    name: str
    description: str | None = None
    provider: str
    source_type: str
    source_reference: str | None = None
    source_url: str | None = None
    data_type: str
    data_origin: str
    layer_group: str | None = None
    spatial_resolution_m: float | None = None
    resolution_note: str | None = None
    temporal_resolution: str | None = None
    temporal_coverage_start: datetime | None = None
    temporal_coverage_end: datetime | None = None
    native_crs: str | None = None
    units: str | None = None
    license: str
    license_url: str | None = None
    citation: str | None = None
    limitations: str | None = None
    status: str
    quality_status: str
    visibility: str
    prototype_source: bool
    is_demo: bool
    last_acquired_at: datetime | None = None
    last_processed_at: datetime | None = None
    asset_count: int = 0
    latest_version: int = 0
    layer_slugs: list[str] = Field(default_factory=list)
    qa_counts: dict[str, int] = Field(default_factory=dict)


class DatasetDetailOut(DatasetSummaryOut):
    assets: list[DataAssetOut] = Field(default_factory=list)
    quality_checks: list[DataQualityCheckOut] = Field(default_factory=list)


class DatasetPatchRequest(BaseModel):
    visibility: Literal["internal", "public"] | None = None
    status: Literal["draft", "available", "stale", "archived"] | None = None
    limitations: str | None = Field(default=None, max_length=2000)


def _asset_to_out(a: DataAsset) -> DataAssetOut:
    return DataAssetOut(
        id=a.id,
        dataset_id=a.dataset_id,
        version=a.version,
        asset_key=a.asset_key,
        asset_type=a.asset_type,
        storage_uri=a.storage_uri,
        checksum_sha256=a.checksum_sha256,
        size_bytes=a.size_bytes,
        crs_epsg=a.crs_epsg,
        source_crs=a.source_crs,
        resolution_m=a.resolution_m,
        acquisition_start=a.acquisition_start,
        acquisition_end=a.acquisition_end,
        acquired_at=a.acquired_at,
        processed_at=a.processed_at,
        produced_by_job_id=a.produced_by_job_id,
        parameters=a.parameters,
        raster_metadata=a.raster_metadata,
        status=a.status,
        is_current=a.is_current,
        superseded_by_id=a.superseded_by_id,
    )


def _qa_to_out(q: DataQualityCheck) -> DataQualityCheckOut:
    return DataQualityCheckOut(
        id=q.id,
        dataset_id=q.dataset_id,
        asset_id=q.asset_id,
        job_id=q.job_id,
        check_type=q.check_type,
        result=q.result,
        metric_value=q.metric_value,
        threshold=q.threshold,
        details=q.details,
        checked_at=q.checked_at,
    )


def _dataset_to_summary(ds: Dataset) -> DatasetSummaryOut:
    current_assets = [a for a in ds.assets if a.is_current]
    latest_version = max((a.version for a in ds.assets), default=0)
    qa_counts = {"passed": 0, "warning": 0, "failed": 0}
    for chk in ds.quality_checks:
        if chk.result in qa_counts:
            qa_counts[chk.result] += 1

    return DatasetSummaryOut(
        id=ds.id,
        slug=ds.slug,
        name=ds.name,
        description=ds.description,
        provider=ds.provider,
        source_type=ds.source_type,
        source_reference=ds.source_reference,
        source_url=ds.source_url,
        data_type=ds.data_type,
        data_origin=ds.data_origin,
        layer_group=ds.layer_group,
        spatial_resolution_m=ds.spatial_resolution_m,
        resolution_note=ds.resolution_note,
        temporal_resolution=ds.temporal_resolution,
        temporal_coverage_start=ds.temporal_coverage_start,
        temporal_coverage_end=ds.temporal_coverage_end,
        native_crs=ds.native_crs,
        units=ds.units,
        license=ds.license,
        license_url=ds.license_url,
        citation=ds.citation,
        limitations=ds.limitations,
        status=ds.status,
        quality_status=ds.quality_status,
        visibility=ds.visibility,
        prototype_source=ds.prototype_source,
        is_demo=ds.is_demo,
        last_acquired_at=ds.last_acquired_at,
        last_processed_at=ds.last_processed_at,
        asset_count=len(current_assets),
        latest_version=latest_version,
        layer_slugs=sorted(layer.slug for layer in ds.layers),
        qa_counts=qa_counts,
    )


def _resolve_dataset(db: Session, dataset_ref: str) -> Dataset:
    stmt = select(Dataset).options(
        selectinload(Dataset.assets),
        selectinload(Dataset.layers),
        selectinload(Dataset.quality_checks),
    )
    try:
        uid = UUID(dataset_ref)
        stmt = stmt.where(Dataset.id == uid)
    except ValueError:
        stmt = stmt.where(Dataset.slug == dataset_ref)

    ds = db.execute(stmt).scalar_one_or_none()
    if ds is None:
        raise AppError(
            status_code=404,
            title="Not Found",
            detail=f"Dataset '{dataset_ref}' was not found.",
            error_code="dataset-not-found",
        )
    return ds


@router.get("", response_model=PaginatedResponse[DatasetSummaryOut])
def list_datasets(
    layer_group: str | None = Query(default=None),
    data_origin: str | None = Query(default=None),
    status: str | None = Query(default=None),
    q: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _principal: AuthenticatedPrincipal | None = Depends(require_internal_read_access),
    db: Session = Depends(get_db),
) -> PaginatedResponse[DatasetSummaryOut]:
    """List catalog datasets with asset counts, QA summary, and prototype/origin metadata."""
    stmt = select(Dataset).options(
        selectinload(Dataset.assets),
        selectinload(Dataset.layers),
        selectinload(Dataset.quality_checks),
    )
    count_stmt = select(func.count()).select_from(Dataset)

    if layer_group:
        stmt = stmt.where(Dataset.layer_group == layer_group)
        count_stmt = count_stmt.where(Dataset.layer_group == layer_group)
    if data_origin:
        stmt = stmt.where(Dataset.data_origin == data_origin)
        count_stmt = count_stmt.where(Dataset.data_origin == data_origin)
    if status:
        stmt = stmt.where(Dataset.status == status)
        count_stmt = count_stmt.where(Dataset.status == status)
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        cond = or_(
            Dataset.name.ilike(pattern),
            Dataset.slug.ilike(pattern),
            Dataset.provider.ilike(pattern),
            Dataset.source_reference.ilike(pattern),
        )
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)

    total = int(db.execute(count_stmt).scalar_one())
    rows = (
        db.execute(
            stmt.order_by(Dataset.updated_at.desc(), Dataset.slug.asc()).limit(limit).offset(offset)
        )
        .scalars()
        .all()
    )
    return PaginatedResponse(
        data=[_dataset_to_summary(row) for row in rows],
        meta=PaginationMeta(total=total, limit=limit, offset=offset),
    )


@router.get("/{dataset_ref}", response_model=ApiResponse[DatasetDetailOut])
def get_dataset(
    dataset_ref: str,
    _principal: AuthenticatedPrincipal | None = Depends(require_internal_read_access),
    db: Session = Depends(get_db),
) -> ApiResponse[DatasetDetailOut]:
    """Return full dataset metadata, all versioned assets, and QA check history."""
    ds = _resolve_dataset(db, dataset_ref)
    summary = _dataset_to_summary(ds)
    sorted_assets = sorted(ds.assets, key=lambda a: (not a.is_current, a.asset_key, -a.version))
    sorted_qa = sorted(ds.quality_checks, key=lambda c: c.checked_at, reverse=True)
    return ApiResponse(
        data=DatasetDetailOut(
            **summary.model_dump(),
            assets=[_asset_to_out(a) for a in sorted_assets],
            quality_checks=[_qa_to_out(c) for c in sorted_qa],
        )
    )


@router.get("/{dataset_ref}/assets", response_model=PaginatedResponse[DataAssetOut])
def list_dataset_assets(
    dataset_ref: str,
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _principal: AuthenticatedPrincipal | None = Depends(require_internal_read_access),
    db: Session = Depends(get_db),
) -> PaginatedResponse[DataAssetOut]:
    ds = _resolve_dataset(db, dataset_ref)
    total = int(
        db.execute(
            select(func.count()).select_from(DataAsset).where(DataAsset.dataset_id == ds.id)
        ).scalar_one()
    )
    rows = (
        db.execute(
            select(DataAsset)
            .where(DataAsset.dataset_id == ds.id)
            .order_by(
                DataAsset.is_current.desc(), DataAsset.asset_key.asc(), DataAsset.version.desc()
            )
            .limit(limit)
            .offset(offset)
        )
        .scalars()
        .all()
    )
    return PaginatedResponse(
        data=[_asset_to_out(a) for a in rows],
        meta=PaginationMeta(total=total, limit=limit, offset=offset),
    )


@router.get("/{dataset_ref}/quality-checks", response_model=PaginatedResponse[DataQualityCheckOut])
def list_dataset_quality_checks(
    dataset_ref: str,
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _principal: AuthenticatedPrincipal | None = Depends(require_internal_read_access),
    db: Session = Depends(get_db),
) -> PaginatedResponse[DataQualityCheckOut]:
    ds = _resolve_dataset(db, dataset_ref)
    total = int(
        db.execute(
            select(func.count())
            .select_from(DataQualityCheck)
            .where(DataQualityCheck.dataset_id == ds.id)
        ).scalar_one()
    )
    rows = (
        db.execute(
            select(DataQualityCheck)
            .where(DataQualityCheck.dataset_id == ds.id)
            .order_by(DataQualityCheck.checked_at.desc())
            .limit(limit)
            .offset(offset)
        )
        .scalars()
        .all()
    )
    return PaginatedResponse(
        data=[_qa_to_out(c) for c in rows],
        meta=PaginationMeta(total=total, limit=limit, offset=offset),
    )


@router.patch("/{dataset_ref}", response_model=ApiResponse[DatasetSummaryOut])
def patch_dataset(
    dataset_ref: str,
    payload: DatasetPatchRequest,
    request: Request,
    _csrf: None = Depends(require_csrf),
    principal: AuthenticatedPrincipal = Depends(require_permission(Permission.MANAGE_DATA)),
    db: Session = Depends(get_db),
) -> ApiResponse[DatasetSummaryOut]:
    """Update dataset visibility/status/limitations (analyst/admin + CSRF; enforces ADR-035)."""
    ds = _resolve_dataset(db, dataset_ref)

    if payload.visibility == "public" and ds.prototype_source:
        raise AppError(
            status_code=422,
            title="Unprocessable Entity",
            detail=(
                "Dataset berlabel prototype_source=true tidak boleh diubah menjadi "
                "visibility='public' (ADR-035)."
            ),
            error_code="prototype-public-forbidden",
        )

    before = {
        "visibility": ds.visibility,
        "status": ds.status,
        "limitations": ds.limitations,
    }
    if payload.visibility is not None:
        ds.visibility = payload.visibility
    if payload.status is not None:
        ds.status = payload.status
    if payload.limitations is not None:
        ds.limitations = payload.limitations

    record_audit_log(
        db,
        action="dataset.updated",
        entity_type="dataset",
        entity_id=str(ds.id),
        actor_user_id=principal.id,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
        details={
            "before": before,
            "after": {
                "visibility": ds.visibility,
                "status": ds.status,
                "limitations": ds.limitations,
            },
        },
    )
    db.commit()
    return ApiResponse(data=_dataset_to_summary(ds))
