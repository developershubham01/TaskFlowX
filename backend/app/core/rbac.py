"""Workspace-scoped Role-Based Access Control (RBAC) permission matrix."""

from __future__ import annotations

import enum


class Permission(enum.StrEnum):
    WORKSPACE_READ = "workspace:read"
    WORKSPACE_UPDATE = "workspace:update"
    WORKSPACE_DELETE = "workspace:delete"
    MEMBERS_READ = "members:read"
    MEMBERS_MANAGE = "members:manage"
    WORKFLOWS_READ = "workflows:read"
    WORKFLOWS_WRITE = "workflows:write"
    WORKFLOWS_PUBLISH = "workflows:publish"
    WORKFLOWS_DELETE = "workflows:delete"
    RUNS_READ = "runs:read"
    RUNS_CREATE = "runs:create"
    RUNS_CANCEL = "runs:cancel"
    SCHEDULES_READ = "schedules:read"
    SCHEDULES_MANAGE = "schedules:manage"
    LOGS_READ = "logs:read"
    AUDIT_READ = "audit:read"


ROLE_PERMISSIONS: dict[str, frozenset[Permission]] = {
    "owner": frozenset(Permission),
    "admin": frozenset(p for p in Permission if p != Permission.WORKSPACE_DELETE),
    "developer": frozenset(
        {
            Permission.WORKSPACE_READ,
            Permission.MEMBERS_READ,
            Permission.WORKFLOWS_READ,
            Permission.WORKFLOWS_WRITE,
            Permission.WORKFLOWS_PUBLISH,
            Permission.RUNS_READ,
            Permission.RUNS_CREATE,
            Permission.RUNS_CANCEL,
            Permission.SCHEDULES_READ,
            Permission.SCHEDULES_MANAGE,
            Permission.LOGS_READ,
        }
    ),
    # Backward-compatible alias for Phase 04 seeded "operator" role
    "operator": frozenset(
        {
            Permission.WORKSPACE_READ,
            Permission.MEMBERS_READ,
            Permission.WORKFLOWS_READ,
            Permission.RUNS_READ,
            Permission.RUNS_CREATE,
            Permission.RUNS_CANCEL,
            Permission.SCHEDULES_READ,
            Permission.SCHEDULES_MANAGE,
            Permission.LOGS_READ,
        }
    ),
    "viewer": frozenset(
        {
            Permission.WORKSPACE_READ,
            Permission.MEMBERS_READ,
            Permission.WORKFLOWS_READ,
            Permission.RUNS_READ,
            Permission.SCHEDULES_READ,
            Permission.LOGS_READ,
        }
    ),
}

CANONICAL_ROLES: tuple[str, ...] = ("owner", "admin", "developer", "viewer")


def has_permission(role_name: str, permission: Permission) -> bool:
    """Return True if the role grants the given permission."""
    perms = ROLE_PERMISSIONS.get(role_name.lower(), frozenset())
    return permission in perms


def role_permissions_dict(role_name: str) -> dict[str, list[str]]:
    """Return sorted permission strings for persistence in Role.permissions JSONB."""
    perms = sorted(p.value for p in ROLE_PERMISSIONS.get(role_name.lower(), frozenset()))
    return {"permissions": perms}
