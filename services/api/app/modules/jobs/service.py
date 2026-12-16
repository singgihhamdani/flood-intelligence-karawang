"""Processing jobs lifecycle service backed by PostgreSQL (ADR-003, PROTOTYPE_PLAN §2)."""

from __future__ import annotations

import hashlib
import json
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import utc_now
from app.modules.jobs.models import ProcessingJob, ProcessingLog


class IdempotentJobExistsError(Exception):
    """Raised when an active or completed job with the same idempotency key already exists."""

    def __init__(self, existing_job: ProcessingJob) -> None:
        super().__init__(
            f"Job '{existing_job.job_type}' already exists with status '{existing_job.status}' "
            f"(id={existing_job.id}). Pass --force to create a new versioned run."
        )
        self.existing_job = existing_job


def compute_idempotency_key(job_type: str, parameters: dict[str, Any]) -> str:
    """Compute deterministic SHA-256 idempotency key from job_type and normalized parameters."""
    canonical = json.dumps(
        {"job_type": job_type, "parameters": parameters},
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def start_job(
    db: Session,
    *,
    job_type: str,
    parameters: dict[str, Any],
    requested_by: UUID | None = None,
    force: bool = False,
) -> ProcessingJob:
    """Create and start a processing job row, enforcing idempotency unless force=True."""
    params = dict(parameters)
    if force:
        params["_forced_at"] = utc_now().isoformat()

    idem_key = compute_idempotency_key(job_type, params)
    existing = db.execute(
        select(ProcessingJob).where(
            ProcessingJob.idempotency_key == idem_key,
            ProcessingJob.status.in_(("queued", "running", "completed")),
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise IdempotentJobExistsError(existing)

    now = utc_now()
    job = ProcessingJob(
        job_type=job_type,
        status="running",
        idempotency_key=idem_key,
        parameters=params,
        requested_by=requested_by,
        queued_at=now,
        started_at=now,
        progress=5.0,
    )
    db.add(job)
    db.flush()

    log_job_step(
        db,
        job_id=job.id,
        step="start",
        message=f"Memulai job '{job_type}'.",
        context={"parameters": params},
    )
    db.commit()
    return job


def log_job_step(
    db: Session,
    *,
    job_id: UUID,
    step: str,
    message: str,
    level: str = "info",
    progress: float | None = None,
    context: dict[str, Any] | None = None,
) -> ProcessingLog:
    """Append a structured log record to `processing_logs` and optionally update job progress."""
    entry = ProcessingLog(
        job_id=job_id,
        level=level,
        step=step,
        message=message,
        context=context,
    )
    db.add(entry)
    if progress is not None:
        job = db.get(ProcessingJob, job_id)
        if job is not None:
            job.progress = max(0.0, min(100.0, float(progress)))
    db.flush()
    return entry


def complete_job(
    db: Session,
    job: ProcessingJob,
    *,
    result_summary: dict[str, Any],
) -> ProcessingJob:
    """Mark a running job as completed with summary metadata and log completion."""
    job.status = "completed"
    job.progress = 100.0
    job.finished_at = utc_now()
    job.result_summary = result_summary
    log_job_step(
        db,
        job_id=job.id,
        step="complete",
        message="Job selesai dengan sukses.",
        context=result_summary,
    )
    db.commit()
    return job


def fail_job(
    db: Session,
    job: ProcessingJob,
    *,
    error_code: str,
    error_message: str,
) -> ProcessingJob:
    """Mark a running job as failed without losing diagnostic logs."""
    db.rollback()
    persisted = db.get(ProcessingJob, job.id)
    if persisted is None:
        return job
    persisted.status = "failed"
    persisted.finished_at = utc_now()
    persisted.error_code = error_code
    persisted.error_message = error_message[:2000]
    log_job_step(
        db,
        job_id=persisted.id,
        step="error",
        level="error",
        message=error_message[:2000],
        context={"error_code": error_code},
    )
    db.commit()
    return persisted
