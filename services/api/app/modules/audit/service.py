"""Service helper for recording append-only audit log entries."""

from __future__ import annotations

import ipaddress
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.modules.audit.models import AuditLog


def normalize_ip_address(raw_ip: str | None) -> str | None:
    """Return canonical IPv4/IPv6 string valid for PostgreSQL INET, or None if invalid."""
    if not raw_ip:
        return None
    try:
        return str(ipaddress.ip_address(raw_ip.strip()))
    except ValueError:
        return None


def record_audit_log(
    db: Session,
    *,
    action: str,
    entity_type: str,
    entity_id: str | None = None,
    actor_user_id: UUID | None = None,
    request_id: str | None = None,
    ip_address: str | None = None,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    """Append an immutable audit log record within the caller's DB transaction."""
    entry = AuditLog(
        actor_user_id=actor_user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        request_id=request_id,
        ip_address=normalize_ip_address(ip_address),
        details=details or {},
    )
    db.add(entry)
    db.flush()
    return entry
