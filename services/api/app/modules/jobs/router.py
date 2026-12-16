"""Endpoints for GET /api/v1/processing-jobs, /{id}, and /{id}/logs (analyst/operator/admin)."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import AppError
from app.core.responses import ApiResponse, PaginatedResponse, PaginationMeta
from app.modules.auth.dependencies import require_permission
from app.modules.auth.permissions import Permission
from app.modules.auth.service import AuthenticatedPrincipal
from app.modules.jobs.models import ProcessingJob, ProcessingLog

router = APIRouter(prefix="/processing-jobs", tags=["jobs"])


class ProcessingJobOut(BaseModel):
    id: UUID
    job_type: str
    status: str
    progress: float
    attempt: int
    parameters: dict[str, Any]
    queued_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    error_code: str | None = None
    error_message: str | None = None
    result_summary: dict[str, Any] | None = None


class ProcessingLogOut(BaseModel):
    id: int
    job_id: UUID
    logged_at: datetime
    level: str
    step: str | None = None
    message: str
    context: dict[str, Any] | None = None


def _job_to_out(job: ProcessingJob) -> ProcessingJobOut:
    return ProcessingJobOut(
        id=job.id,
        job_type=job.job_type,
        status=job.status,
        progress=job.progress,
        attempt=job.attempt,
        parameters=job.parameters,
        queued_at=job.queued_at,
        started_at=job.started_at,
        finished_at=job.finished_at,
        error_code=job.error_code,
        error_message=job.error_message,
        result_summary=job.result_summary,
    )


@router.get("", response_model=PaginatedResponse[ProcessingJobOut])
def list_processing_jobs(
    status: str | None = Query(default=None),
    job_type: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _principal: AuthenticatedPrincipal = Depends(require_permission(Permission.REVIEW_DETECTIONS)),
    db: Session = Depends(get_db),
) -> PaginatedResponse[ProcessingJobOut]:
    """List processing jobs (accessible to admin, analyst, operator; 403 for viewer)."""
    stmt = select(ProcessingJob)
    count_stmt = select(func.count()).select_from(ProcessingJob)
    if status:
        stmt = stmt.where(ProcessingJob.status == status)
        count_stmt = count_stmt.where(ProcessingJob.status == status)
    if job_type:
        stmt = stmt.where(ProcessingJob.job_type == job_type)
        count_stmt = count_stmt.where(ProcessingJob.job_type == job_type)

    total = int(db.execute(count_stmt).scalar_one())
    rows = (
        db.execute(stmt.order_by(ProcessingJob.queued_at.desc()).limit(limit).offset(offset))
        .scalars()
        .all()
    )
    return PaginatedResponse(
        data=[_job_to_out(row) for row in rows],
        meta=PaginationMeta(total=total, limit=limit, offset=offset),
    )


@router.get("/{job_id}", response_model=ApiResponse[ProcessingJobOut])
def get_processing_job(
    job_id: UUID,
    _principal: AuthenticatedPrincipal = Depends(require_permission(Permission.REVIEW_DETECTIONS)),
    db: Session = Depends(get_db),
) -> ApiResponse[ProcessingJobOut]:
    job = db.get(ProcessingJob, job_id)
    if job is None:
        raise AppError(
            status_code=404,
            title="Not Found",
            detail=f"Processing job '{job_id}' was not found.",
            error_code="job-not-found",
        )
    return ApiResponse(data=_job_to_out(job))


@router.get("/{job_id}/logs", response_model=PaginatedResponse[ProcessingLogOut])
def get_processing_job_logs(
    job_id: UUID,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _principal: AuthenticatedPrincipal = Depends(require_permission(Permission.REVIEW_DETECTIONS)),
    db: Session = Depends(get_db),
) -> PaginatedResponse[ProcessingLogOut]:
    if db.get(ProcessingJob, job_id) is None:
        raise AppError(
            status_code=404,
            title="Not Found",
            detail=f"Processing job '{job_id}' was not found.",
            error_code="job-not-found",
        )
    total = int(
        db.execute(
            select(func.count()).select_from(ProcessingLog).where(ProcessingLog.job_id == job_id)
        ).scalar_one()
    )
    logs = (
        db.execute(
            select(ProcessingLog)
            .where(ProcessingLog.job_id == job_id)
            .order_by(ProcessingLog.logged_at.asc())
            .limit(limit)
            .offset(offset)
        )
        .scalars()
        .all()
    )
    return PaginatedResponse(
        data=[
            ProcessingLogOut(
                id=row.id,
                job_id=row.job_id,
                logged_at=row.logged_at,
                level=row.level,
                step=row.step,
                message=row.message,
                context=row.context,
            )
            for row in logs
        ],
        meta=PaginationMeta(total=total, limit=limit, offset=offset),
    )
