"""Auth HTTP endpoints: POST /auth/login, POST /auth/logout, GET /auth/me."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.database import get_db
from app.core.responses import ApiResponse
from app.modules.auth.dependencies import require_auth, require_csrf
from app.modules.auth.models import User
from app.modules.auth.schemas import AuthUserOut, LoginRequest, LogoutOut
from app.modules.auth.security import (
    CSRF_COOKIE_NAME,
    SESSION_COOKIE_NAME,
    generate_csrf_token,
)
from app.modules.auth.service import AuthenticatedPrincipal, login_user, logout_session

router = APIRouter(prefix="/auth", tags=["auth"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client is not None else None


@router.post("/login", response_model=ApiResponse[AuthUserOut])
def post_login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> ApiResponse[AuthUserOut]:
    """Authenticate email + password via Argon2id and issue HttpOnly session + CSRF cookies."""
    settings: Settings = request.app.state.settings
    request_id = getattr(request.state, "request_id", None)

    principal, raw_token, user = login_user(
        db,
        email=payload.email,
        password=payload.password,
        session_ttl_hours=settings.session_ttl_hours,
        ip_address=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
        request_id=request_id,
    )

    max_age = settings.session_ttl_hours * 3600
    csrf_token = generate_csrf_token()
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw_token,
        max_age=max_age,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="lax",
        path="/",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        max_age=max_age,
        httponly=False,
        secure=settings.session_cookie_secure,
        samesite="lax",
        path="/",
    )

    return ApiResponse(
        data=AuthUserOut(
            id=principal.id,
            email=principal.email,
            full_name=principal.full_name,
            is_active=principal.is_active,
            roles=list(principal.roles),
            permissions=sorted(p.value for p in principal.permissions),
            last_login_at=user.last_login_at,
        )
    )


@router.post("/logout", response_model=ApiResponse[LogoutOut])
def post_logout(
    request: Request,
    response: Response,
    _csrf: None = Depends(require_csrf),
    principal: AuthenticatedPrincipal = Depends(require_auth),
    db: Session = Depends(get_db),
) -> ApiResponse[LogoutOut]:
    """Revoke the active session (requires valid session + CSRF header) and clear cookies."""
    request_id = getattr(request.state, "request_id", None)
    logout_session(
        db,
        session_id=principal.session_id,
        actor_user_id=principal.id,
        ip_address=_client_ip(request),
        request_id=request_id,
    )
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    response.delete_cookie(key=CSRF_COOKIE_NAME, path="/")
    return ApiResponse(data=LogoutOut())


@router.get("/me", response_model=ApiResponse[AuthUserOut])
def get_me(
    principal: AuthenticatedPrincipal = Depends(require_auth),
    db: Session = Depends(get_db),
) -> ApiResponse[AuthUserOut]:
    """Return the authenticated user's profile, roles, and resolved permissions."""
    user = db.get(User, principal.id)
    return ApiResponse(
        data=AuthUserOut(
            id=principal.id,
            email=principal.email,
            full_name=principal.full_name,
            is_active=principal.is_active,
            roles=list(principal.roles),
            permissions=sorted(p.value for p in principal.permissions),
            last_login_at=user.last_login_at if user is not None else None,
        )
    )
