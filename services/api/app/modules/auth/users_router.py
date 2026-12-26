"""Admin user & RBAC role management endpoints (/api/v1/users, FR-01)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.database import get_db, utc_now
from app.core.errors import AppError
from app.core.responses import ApiResponse, PaginatedResponse, PaginationMeta
from app.modules.audit.service import record_audit_log
from app.modules.auth.dependencies import require_csrf, require_permission
from app.modules.auth.models import Role, User, UserRole, UserSession
from app.modules.auth.permissions import Permission, RoleCode
from app.modules.auth.schemas import UserCreateIn, UserSummaryOut, UserUpdateIn
from app.modules.auth.security import hash_password
from app.modules.auth.service import AuthenticatedPrincipal, create_user_with_roles

router = APIRouter(prefix="/users", tags=["users"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client is not None else None


def _to_user_out(user: User) -> UserSummaryOut:
    return UserSummaryOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        roles=sorted({link.role.code for link in user.role_links}),
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )


@router.get("", response_model=PaginatedResponse[UserSummaryOut])
def list_users(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _principal: AuthenticatedPrincipal = Depends(require_permission(Permission.MANAGE_USERS)),
    db: Session = Depends(get_db),
) -> PaginatedResponse[UserSummaryOut]:
    """List all users and their assigned RBAC roles (admin-only)."""
    total = int(db.execute(select(func.count()).select_from(User)).scalar_one())
    users = (
        db.execute(
            select(User)
            .options(selectinload(User.role_links).selectinload(UserRole.role))
            .order_by(User.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        .scalars()
        .all()
    )
    return PaginatedResponse(
        data=[_to_user_out(u) for u in users],
        meta=PaginationMeta(total=total, limit=limit, offset=offset),
    )


@router.post("", response_model=ApiResponse[UserSummaryOut], status_code=201)
def create_user(
    payload: UserCreateIn,
    _csrf: None = Depends(require_csrf),
    principal: AuthenticatedPrincipal = Depends(require_permission(Permission.MANAGE_USERS)),
    db: Session = Depends(get_db),
) -> ApiResponse[UserSummaryOut]:
    """Create a new user with Argon2id password and RBAC roles (admin-only)."""
    try:
        user, _ = create_user_with_roles(
            db,
            email=payload.email,
            full_name=payload.full_name,
            password=payload.password,
            role_codes=payload.roles,
            actor_user_id=principal.id,
        )
        db.commit()
    except ValueError as exc:
        db.rollback()
        raise AppError(
            status_code=422,
            title="Validation Error",
            detail=str(exc),
            error_code="invalid-user-payload",
        ) from exc
    return ApiResponse(data=_to_user_out(user))


@router.patch("/{user_id}", response_model=ApiResponse[UserSummaryOut])
def update_user(
    user_id: UUID,
    payload: UserUpdateIn,
    request: Request,
    _csrf: None = Depends(require_csrf),
    principal: AuthenticatedPrincipal = Depends(require_permission(Permission.MANAGE_USERS)),
    db: Session = Depends(get_db),
) -> ApiResponse[UserSummaryOut]:
    """Update user profile, active status, RBAC roles, or reset password (admin-only)."""
    user = db.execute(
        select(User)
        .options(selectinload(User.role_links).selectinload(UserRole.role))
        .where(User.id == user_id)
    ).scalar_one_or_none()
    if user is None:
        raise AppError(
            status_code=404,
            title="Not Found",
            detail="Pengguna tidak ditemukan.",
            error_code="user-not-found",
        )

    is_self = user.id == principal.id
    if is_self and payload.is_active is False:
        raise AppError(
            status_code=422,
            title="Validation Error",
            detail="Anda tidak dapat menonaktifkan akun Anda sendiri.",
            error_code="cannot-deactivate-self",
        )
    if is_self and payload.roles is not None and RoleCode.ADMIN.value not in payload.roles:
        raise AppError(
            status_code=422,
            title="Validation Error",
            detail="Anda tidak dapat mencabut peran admin dari akun Anda sendiri.",
            error_code="cannot-remove-own-admin",
        )

    before_roles = sorted({link.role.code for link in user.role_links})
    before_active = user.is_active
    before_name = user.full_name
    now = utc_now()

    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()

    if payload.is_active is not None:
        user.is_active = payload.is_active
        if not payload.is_active:
            sessions = (
                db.execute(
                    select(UserSession).where(
                        UserSession.user_id == user.id,
                        UserSession.revoked_at.is_(None),
                    )
                )
                .scalars()
                .all()
            )
            for s in sessions:
                s.revoked_at = now

    if payload.password is not None:
        user.password_hash = hash_password(payload.password)
        user.password_changed_at = now

    if payload.roles is not None:
        try:
            valid_codes = [RoleCode(code).value for code in payload.roles]
        except ValueError as exc:
            raise AppError(
                status_code=422,
                title="Validation Error",
                detail=f"Peran tidak valid: {exc}",
                error_code="invalid-role-code",
            ) from exc
        roles = db.execute(select(Role).where(Role.code.in_(valid_codes))).scalars().all()
        found_codes = {r.code for r in roles}
        missing = set(valid_codes) - found_codes
        if missing:
            raise AppError(
                status_code=422,
                title="Validation Error",
                detail=f"Peran tidak ditemukan di basis data: {sorted(missing)}",
                error_code="roles-not-found",
            )
        user.role_links.clear()
        db.flush()
        for role in roles:
            db.add(UserRole(user_id=user.id, role_id=role.id, granted_by=principal.id))

    user.updated_at = now
    db.flush()

    refreshed = db.execute(
        select(User)
        .options(selectinload(User.role_links).selectinload(UserRole.role))
        .where(User.id == user.id)
    ).scalar_one()
    after_roles = sorted({link.role.code for link in refreshed.role_links})

    record_audit_log(
        db,
        action="user.updated",
        entity_type="user",
        entity_id=str(user.id),
        actor_user_id=principal.id,
        request_id=getattr(request.state, "request_id", None),
        ip_address=_client_ip(request),
        details={
            "email": user.email,
            "before": {
                "full_name": before_name,
                "is_active": before_active,
                "roles": before_roles,
            },
            "after": {
                "full_name": refreshed.full_name,
                "is_active": refreshed.is_active,
                "roles": after_roles,
                "password_reset": payload.password is not None,
            },
        },
    )
    db.commit()
    return ApiResponse(data=_to_user_out(refreshed))
