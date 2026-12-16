"""RBAC role-to-permission matrix (ARCHITECTURE.md §6.4, ADR-005)."""

from __future__ import annotations

from collections.abc import Iterable
from enum import StrEnum


class RoleCode(StrEnum):
    ADMIN = "admin"
    ANALYST = "analyst"
    OPERATOR = "operator"
    VIEWER = "viewer"


class Permission(StrEnum):
    VIEW_INTERNAL = "view_internal"
    VIEW_PUBLIC = "view_public"
    MANAGE_DATA = "manage_data"
    PUBLISH_LAYER = "publish_layer"
    MANAGE_EVENTS = "manage_events"
    REVIEW_DETECTIONS = "review_detections"
    RUN_ANALYSIS = "run_analysis"
    MANAGE_USERS = "manage_users"
    VIEW_AUDIT = "view_audit"


ROLE_PERMISSIONS: dict[RoleCode, frozenset[Permission]] = {
    RoleCode.ADMIN: frozenset(Permission),
    RoleCode.ANALYST: frozenset(
        {
            Permission.VIEW_INTERNAL,
            Permission.VIEW_PUBLIC,
            Permission.MANAGE_DATA,
            Permission.PUBLISH_LAYER,
            Permission.MANAGE_EVENTS,
            Permission.REVIEW_DETECTIONS,
            Permission.RUN_ANALYSIS,
        }
    ),
    RoleCode.OPERATOR: frozenset(
        {
            Permission.VIEW_INTERNAL,
            Permission.VIEW_PUBLIC,
            Permission.MANAGE_EVENTS,
            Permission.REVIEW_DETECTIONS,
        }
    ),
    RoleCode.VIEWER: frozenset(
        {
            Permission.VIEW_INTERNAL,
            Permission.VIEW_PUBLIC,
        }
    ),
}


def resolve_permissions(role_codes: Iterable[str]) -> frozenset[Permission]:
    """Return the union of permissions granted across the user's assigned role codes."""
    granted: set[Permission] = set()
    for code in role_codes:
        try:
            role = RoleCode(code)
        except ValueError:
            continue
        granted.update(ROLE_PERMISSIONS[role])
    return frozenset(granted)


def has_permission(role_codes: Iterable[str], permission: Permission) -> bool:
    """Return True if any of the user's roles grants the requested permission."""
    return permission in resolve_permissions(role_codes)
