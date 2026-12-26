"""Admin-only append-only audit log query endpoint (GET /api/v1/audit-logs)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.responses import PaginatedResponse, PaginationMeta
from app.modules.audit.models import AuditLog
from app.modules.audit.schemas import AuditLogOut
from app.modules.auth.dependencies import require_permission
from app.modules.auth.models import User
from app.modules.auth.permissions import Permission
from app.modules.auth.service import AuthenticatedPrincipal

router = APIRouter(prefix="/audit-logs", tags=["audit"])


@router.get("", response_model=PaginatedResponse[AuditLogOut])
def list_audit_logs(
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    action: str | None = Query(default=None),
    entity_type: str | None = Query(default=None),
    _principal: AuthenticatedPrincipal = Depends(require_permission(Permission.VIEW_AUDIT)),
    db: Session = Depends(get_db),
) -> PaginatedResponse[AuditLogOut]:
    """Return paginated immutable audit log entries (admin-only)."""
    stmt = select(AuditLog, User.full_name, User.email).outerjoin(
        User, User.id == AuditLog.actor_user_id
    )
    count_stmt = select(func.count()).select_from(AuditLog)
    if action:
        stmt = stmt.where(AuditLog.action == action)
        count_stmt = count_stmt.where(AuditLog.action == action)
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
        count_stmt = count_stmt.where(AuditLog.entity_type == entity_type)

    total = int(db.execute(count_stmt).scalar_one())
    rows = (
        db.execute(stmt.order_by(AuditLog.occurred_at.desc()).limit(limit).offset(offset)).all()
    )
    return PaginatedResponse(
        data=[
            AuditLogOut(
                id=log.id,
                occurred_at=log.occurred_at,
                actor_user_id=log.actor_user_id,
                actor_name=full_name,
                actor_email=email,
                action=log.action,
                entity_type=log.entity_type,
                entity_id=log.entity_id,
                request_id=log.request_id,
                ip_address=str(log.ip_address) if log.ip_address is not None else None,
                details=log.details,
            )
            for log, full_name, email in rows
        ],
        meta=PaginationMeta(total=total, limit=limit, offset=offset),
    )
