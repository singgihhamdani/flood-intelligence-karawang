"""Unit tests for Argon2id password hashing, CSRF validation, and RBAC permission matrix."""

from __future__ import annotations

import pytest

from app.modules.auth.permissions import (
    Permission,
    RoleCode,
    has_permission,
    resolve_permissions,
)
from app.modules.auth.security import (
    generate_csrf_token,
    generate_session_token,
    hash_password,
    hash_session_token,
    verify_csrf_token,
    verify_password,
)


def test_argon2id_password_hash_and_verify() -> None:
    hashed = hash_password("KarawangPilot#2026")
    assert hashed.startswith("$argon2id$")
    assert verify_password(hashed, "KarawangPilot#2026") is True
    assert verify_password(hashed, "wrong-password") is False
    assert verify_password("corrupted-hash", "KarawangPilot#2026") is False


def test_short_password_rejected() -> None:
    with pytest.raises(ValueError, match="at least 8 characters"):
        hash_password("short")


def test_session_token_hashing_and_csrf_validation() -> None:
    raw = generate_session_token()
    assert len(raw) >= 32
    digest = hash_session_token(raw)
    assert len(digest) == 64
    assert digest != raw
    assert hash_session_token(raw) == digest

    csrf = generate_csrf_token()
    assert verify_csrf_token(csrf, csrf) is True
    assert verify_csrf_token(csrf, "different") is False
    assert verify_csrf_token(None, csrf) is False
    assert verify_csrf_token(csrf, None) is False


@pytest.mark.parametrize(
    ("role", "permission", "expected"),
    [
        (RoleCode.ADMIN, Permission.VIEW_INTERNAL, True),
        (RoleCode.ADMIN, Permission.MANAGE_DATA, True),
        (RoleCode.ADMIN, Permission.MANAGE_USERS, True),
        (RoleCode.ADMIN, Permission.VIEW_AUDIT, True),
        (RoleCode.ANALYST, Permission.VIEW_INTERNAL, True),
        (RoleCode.ANALYST, Permission.MANAGE_DATA, True),
        (RoleCode.ANALYST, Permission.PUBLISH_LAYER, True),
        (RoleCode.ANALYST, Permission.REVIEW_DETECTIONS, True),
        (RoleCode.ANALYST, Permission.MANAGE_USERS, False),
        (RoleCode.ANALYST, Permission.VIEW_AUDIT, False),
        (RoleCode.OPERATOR, Permission.VIEW_INTERNAL, True),
        (RoleCode.OPERATOR, Permission.MANAGE_EVENTS, True),
        (RoleCode.OPERATOR, Permission.REVIEW_DETECTIONS, True),
        (RoleCode.OPERATOR, Permission.MANAGE_DATA, False),
        (RoleCode.OPERATOR, Permission.VIEW_AUDIT, False),
        (RoleCode.VIEWER, Permission.VIEW_INTERNAL, True),
        (RoleCode.VIEWER, Permission.VIEW_PUBLIC, True),
        (RoleCode.VIEWER, Permission.MANAGE_DATA, False),
        (RoleCode.VIEWER, Permission.REVIEW_DETECTIONS, False),
        (RoleCode.VIEWER, Permission.VIEW_AUDIT, False),
    ],
)
def test_rbac_permission_matrix(role: RoleCode, permission: Permission, expected: bool) -> None:
    assert has_permission([role.value], permission) is expected


def test_unknown_role_grants_no_permissions() -> None:
    assert resolve_permissions(["nonexistent_role"]) == frozenset()
