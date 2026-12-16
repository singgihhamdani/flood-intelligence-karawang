"""Auth service: Argon2id user creation, login, opaque sessions, and logout."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.database import utc_now
from app.core.errors import AppError
from app.modules.audit.service import normalize_ip_address, record_audit_log
from app.modules.auth.models import Role, User, UserRole, UserSession
from app.modules.auth.permissions import Permission, RoleCode, resolve_permissions
from app.modules.auth.security import (
    generate_session_token,
    hash_password,
    hash_session_token,
    verify_password,
)


@dataclass(frozen=True)
class AuthenticatedPrincipal:
    """Resolved user identity + roles + permissions attached to an authenticated request."""

    id: UUID
    email: str
    full_name: str
    is_active: bool
    roles: tuple[str, ...]
    permissions: frozenset[Permission]
    session_id: UUID


def _build_principal(user: User, session_id: UUID) -> AuthenticatedPrincipal:
    role_codes = tuple(sorted({link.role.code for link in user.role_links}))
    return AuthenticatedPrincipal(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        roles=role_codes,
        permissions=resolve_permissions(role_codes),
        session_id=session_id,
    )


def create_user_with_roles(
    db: Session,
    *,
    email: str,
    full_name: str,
    password: str,
    role_codes: list[str],
    actor_user_id: UUID | None = None,
    idempotent: bool = False,
) -> tuple[User, bool]:
    """Create a user with Argon2id password hash and assign valid roles (used by CLI & tests)."""
    normalized_email = email.strip().lower()
    if not normalized_email or "@" not in normalized_email:
        raise ValueError("Valid email address is required.")

    existing = db.execute(
        select(User)
        .options(selectinload(User.role_links).selectinload(UserRole.role))
        .where(func.lower(User.email) == normalized_email)
    ).scalar_one_or_none()
    if existing is not None:
        if idempotent:
            return existing, False
        raise AppError(
            status_code=409,
            title="Conflict",
            detail=f"User with email '{normalized_email}' already exists.",
            error_code="user-already-exists",
        )

    valid_codes = [RoleCode(code).value for code in role_codes]
    if not valid_codes:
        raise ValueError("At least one role must be assigned.")

    roles = db.execute(select(Role).where(Role.code.in_(valid_codes))).scalars().all()
    found_codes = {r.code for r in roles}
    missing = set(valid_codes) - found_codes
    if missing:
        raise ValueError(f"Roles not found in database: {sorted(missing)}")

    now = utc_now()
    user = User(
        email=normalized_email,
        full_name=full_name.strip(),
        password_hash=hash_password(password),
        is_active=True,
        password_changed_at=now,
        created_by=actor_user_id,
    )
    db.add(user)
    db.flush()

    for role in roles:
        db.add(UserRole(user_id=user.id, role_id=role.id, granted_by=actor_user_id))

    record_audit_log(
        db,
        action="user.created",
        entity_type="user",
        entity_id=str(user.id),
        actor_user_id=actor_user_id,
        details={"email": normalized_email, "roles": sorted(found_codes)},
    )
    db.flush()

    refreshed = db.execute(
        select(User)
        .options(selectinload(User.role_links).selectinload(UserRole.role))
        .where(User.id == user.id)
    ).scalar_one()
    return refreshed, True


def login_user(
    db: Session,
    *,
    email: str,
    password: str,
    session_ttl_hours: int,
    ip_address: str | None = None,
    user_agent: str | None = None,
    request_id: str | None = None,
) -> tuple[AuthenticatedPrincipal, str, User]:
    """Authenticate credentials via Argon2id and issue a persisted opaque session token."""
    normalized_email = email.strip().lower()
    user = db.execute(
        select(User)
        .options(selectinload(User.role_links).selectinload(UserRole.role))
        .where(func.lower(User.email) == normalized_email)
    ).scalar_one_or_none()

    if user is None or not user.is_active or not verify_password(user.password_hash, password):
        record_audit_log(
            db,
            action="auth.login_failed",
            entity_type="user",
            entity_id=str(user.id) if user is not None else None,
            request_id=request_id,
            ip_address=ip_address,
            details={"email": normalized_email},
        )
        db.commit()
        raise AppError(
            status_code=401,
            title="Unauthorized",
            detail="Email atau kata sandi tidak valid.",
            error_code="invalid-credentials",
        )

    now = utc_now()
    raw_token = generate_session_token()
    session_row = UserSession(
        user_id=user.id,
        token_hash=hash_session_token(raw_token),
        expires_at=now + timedelta(hours=session_ttl_hours),
        ip_address=normalize_ip_address(ip_address),
        user_agent=user_agent[:512] if user_agent else None,
    )
    user.last_login_at = now
    db.add(session_row)
    db.flush()

    principal = _build_principal(user, session_row.id)
    record_audit_log(
        db,
        action="auth.login",
        entity_type="user_session",
        entity_id=str(session_row.id),
        actor_user_id=user.id,
        request_id=request_id,
        ip_address=ip_address,
        details={"email": user.email, "roles": list(principal.roles)},
    )
    db.commit()
    return principal, raw_token, user


def resolve_session_principal(db: Session, raw_token: str) -> AuthenticatedPrincipal | None:
    """Resolve an opaque session cookie token to an active AuthenticatedPrincipal."""
    if not raw_token:
        return None
    token_digest = hash_session_token(raw_token)
    now = utc_now()
    session_row = db.execute(
        select(UserSession)
        .options(
            selectinload(UserSession.user).selectinload(User.role_links).selectinload(UserRole.role)
        )
        .where(
            UserSession.token_hash == token_digest,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > now,
        )
    ).scalar_one_or_none()
    if session_row is None or not session_row.user.is_active:
        return None
    return _build_principal(session_row.user, session_row.id)


def logout_session(
    db: Session,
    *,
    session_id: UUID,
    actor_user_id: UUID,
    ip_address: str | None = None,
    request_id: str | None = None,
) -> None:
    """Revoke an active user session and record an audit log entry."""
    session_row = db.execute(
        select(UserSession).where(UserSession.id == session_id)
    ).scalar_one_or_none()
    if session_row is not None and session_row.revoked_at is None:
        session_row.revoked_at = utc_now()
    record_audit_log(
        db,
        action="auth.logout",
        entity_type="user_session",
        entity_id=str(session_id),
        actor_user_id=actor_user_id,
        request_id=request_id,
        ip_address=ip_address,
    )
    db.commit()
