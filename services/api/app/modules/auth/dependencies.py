"""FastAPI dependencies for session authentication, double-submit CSRF, and RBAC."""

from __future__ import annotations

from collections.abc import Callable

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.database import get_db
from app.core.errors import AppError
from app.modules.auth.permissions import Permission
from app.modules.auth.security import (
    CSRF_COOKIE_NAME,
    CSRF_HEADER_NAME,
    SESSION_COOKIE_NAME,
    verify_csrf_token,
)
from app.modules.auth.service import AuthenticatedPrincipal, resolve_session_principal


def get_optional_principal(
    request: Request,
    db: Session = Depends(get_db),
) -> AuthenticatedPrincipal | None:
    """Resolve the current user if a valid HttpOnly session cookie is present."""
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    if not raw_token:
        return None
    return resolve_session_principal(db, raw_token)


def require_auth(
    principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
) -> AuthenticatedPrincipal:
    """Require an authenticated, active session; returns RFC 9457 401 otherwise."""
    if principal is None:
        raise AppError(
            status_code=401,
            title="Unauthorized",
            detail="Autentikasi diperlukan untuk mengakses resource ini.",
            error_code="auth-required",
        )
    return principal


def require_csrf(request: Request) -> None:
    """Enforce double-submit CSRF cookie vs X-CSRF-Token header on state-changing requests."""
    cookie_token = request.cookies.get(CSRF_COOKIE_NAME)
    header_token = request.headers.get(CSRF_HEADER_NAME)
    if not verify_csrf_token(cookie_token, header_token):
        raise AppError(
            status_code=403,
            title="Forbidden",
            detail="Token CSRF tidak valid atau tidak ditemukan pada header X-CSRF-Token.",
            error_code="csrf-invalid",
        )


def require_permission(
    permission: Permission,
) -> Callable[[AuthenticatedPrincipal], AuthenticatedPrincipal]:
    """Dependency factory enforcing RBAC permission checks (returns RFC 9457 403 on denial)."""

    def _dependency(
        principal: AuthenticatedPrincipal = Depends(require_auth),
    ) -> AuthenticatedPrincipal:
        if permission not in principal.permissions:
            raise AppError(
                status_code=403,
                title="Forbidden",
                detail=f"Peran Anda tidak memiliki izin '{permission.value}'.",
                error_code="permission-denied",
            )
        return principal

    return _dependency


def require_internal_read_access(
    request: Request,
    principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
) -> AuthenticatedPrincipal | None:
    """Enforce VIEW_INTERNAL on read routes when REQUIRE_AUTH_FOR_INTERNAL_READS is enabled.

    In staging/production this flag is guaranteed True by fail-fast Settings validation.
    In local prototype development it may be False for frictionless read-only map exploration.
    """
    settings: Settings = request.app.state.settings
    if not settings.require_auth_for_internal_reads:
        return principal
    if principal is None:
        raise AppError(
            status_code=401,
            title="Unauthorized",
            detail="Autentikasi diperlukan untuk membaca data internal.",
            error_code="auth-required",
        )
    if Permission.VIEW_INTERNAL not in principal.permissions:
        raise AppError(
            status_code=403,
            title="Forbidden",
            detail="Peran Anda tidak memiliki izin melihat data internal.",
            error_code="permission-denied",
        )
    return principal
