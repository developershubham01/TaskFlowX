"""Workspace management, membership RBAC enforcement, and audit logging."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import CANONICAL_ROLES, Permission, has_permission, role_permissions_dict
from app.db.models import (
    AuditLog,
    Role,
    User,
    WorkflowRun,
    WorkflowRunState,
    Workspace,
    WorkspaceMembership,
)
from app.schemas.workspace import (
    MemberAddRequest,
    MemberRead,
    MemberUpdateRequest,
    WorkspaceCreate,
    WorkspaceUpdate,
)
from app.services.exceptions import AuthorizationError, ConflictError, NotFoundError


class WorkspaceService:
    """Handles workspace CRUD, RBAC role resolution, and last-owner protection."""

    @staticmethod
    async def ensure_canonical_roles(session: AsyncSession) -> dict[str, Role]:
        existing = {
            role.name.lower(): role
            for role in (await session.execute(select(Role))).scalars().all()
        }
        for role_name in CANONICAL_ROLES:
            if role_name not in existing:
                role = Role(
                    name=role_name,
                    description=f"Workspace {role_name} role",
                    permissions=role_permissions_dict(role_name),
                )
                session.add(role)
                existing[role_name] = role
        await session.flush()
        return existing

    @staticmethod
    async def get_membership_role(
        session: AsyncSession, workspace_id: uuid.UUID, user_id: uuid.UUID
    ) -> str:
        stmt = (
            select(Role.name)
            .join(WorkspaceMembership, WorkspaceMembership.role_id == Role.id)
            .join(Workspace, Workspace.id == WorkspaceMembership.workspace_id)
            .where(
                WorkspaceMembership.workspace_id == workspace_id,
                WorkspaceMembership.user_id == user_id,
                Workspace.is_active.is_(True),
            )
        )
        role_name = (await session.execute(stmt)).scalar_one_or_none()
        if role_name is None:
            raise AuthorizationError("Access to workspace denied")
        return role_name

    @staticmethod
    async def require_permission(
        session: AsyncSession,
        workspace_id: uuid.UUID,
        user_id: uuid.UUID,
        permission: Permission,
    ) -> str:
        role_name = await WorkspaceService.get_membership_role(session, workspace_id, user_id)
        if not has_permission(role_name, permission):
            raise AuthorizationError(f"Missing required permission: {permission.value}")
        return role_name

    @staticmethod
    async def create_workspace(
        session: AsyncSession, payload: WorkspaceCreate, actor_user_id: uuid.UUID
    ) -> Workspace:
        roles = await WorkspaceService.ensure_canonical_roles(session)
        workspace = Workspace(
            name=payload.name,
            slug=payload.slug,
            description=payload.description,
            created_by_user_id=actor_user_id,
        )
        session.add(workspace)
        try:
            await session.flush()
        except IntegrityError as exc:
            raise ConflictError(f"Workspace slug '{payload.slug}' is already in use") from exc

        session.add(
            WorkspaceMembership(
                workspace_id=workspace.id,
                user_id=actor_user_id,
                role_id=roles["owner"].id,
            )
        )
        session.add(
            AuditLog(
                workspace_id=workspace.id,
                actor_user_id=actor_user_id,
                action="workspace_created",
                resource_type="workspace",
                resource_id=workspace.id,
                details={"slug": workspace.slug},
            )
        )
        await session.flush()
        return workspace

    @staticmethod
    async def list_workspaces(
        session: AsyncSession, user_id: uuid.UUID, *, limit: int = 50, offset: int = 0
    ) -> list[Workspace]:
        stmt = (
            select(Workspace)
            .join(WorkspaceMembership, WorkspaceMembership.workspace_id == Workspace.id)
            .where(
                WorkspaceMembership.user_id == user_id,
                Workspace.is_active.is_(True),
            )
            .order_by(Workspace.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list((await session.execute(stmt)).scalars().all())

    @staticmethod
    async def get_workspace(
        session: AsyncSession, workspace_id: uuid.UUID, user_id: uuid.UUID
    ) -> Workspace:
        await WorkspaceService.require_permission(
            session, workspace_id, user_id, Permission.WORKSPACE_READ
        )
        workspace = (
            await session.execute(
                select(Workspace).where(Workspace.id == workspace_id, Workspace.is_active.is_(True))
            )
        ).scalar_one_or_none()
        if workspace is None:
            raise NotFoundError("Workspace not found")
        return workspace

    @staticmethod
    async def update_workspace(
        session: AsyncSession,
        workspace_id: uuid.UUID,
        payload: WorkspaceUpdate,
        actor_user_id: uuid.UUID,
    ) -> Workspace:
        await WorkspaceService.require_permission(
            session, workspace_id, actor_user_id, Permission.WORKSPACE_UPDATE
        )
        workspace = (
            await session.execute(
                select(Workspace).where(Workspace.id == workspace_id, Workspace.is_active.is_(True))
            )
        ).scalar_one_or_none()
        if workspace is None:
            raise NotFoundError("Workspace not found")

        if payload.name is not None:
            workspace.name = payload.name
        if payload.description is not None:
            workspace.description = payload.description

        session.add(
            AuditLog(
                workspace_id=workspace.id,
                actor_user_id=actor_user_id,
                action="workspace_updated",
                resource_type="workspace",
                resource_id=workspace.id,
                details={},
            )
        )
        await session.flush()
        return workspace

    @staticmethod
    async def archive_workspace(
        session: AsyncSession, workspace_id: uuid.UUID, actor_user_id: uuid.UUID
    ) -> None:
        await WorkspaceService.require_permission(
            session, workspace_id, actor_user_id, Permission.WORKSPACE_DELETE
        )
        active_runs = (
            await session.execute(
                select(func.count(WorkflowRun.id)).where(
                    WorkflowRun.workspace_id == workspace_id,
                    WorkflowRun.state.in_([WorkflowRunState.PENDING, WorkflowRunState.RUNNING]),
                )
            )
        ).scalar_one()
        if int(active_runs) > 0:
            raise ConflictError("Cannot archive workspace with active workflow executions")

        workspace = (
            await session.execute(
                select(Workspace).where(Workspace.id == workspace_id, Workspace.is_active.is_(True))
            )
        ).scalar_one_or_none()
        if workspace is None:
            raise NotFoundError("Workspace not found")
        workspace.is_active = False
        session.add(
            AuditLog(
                workspace_id=workspace.id,
                actor_user_id=actor_user_id,
                action="workspace_archived",
                resource_type="workspace",
                resource_id=workspace.id,
                details={},
            )
        )
        await session.flush()

    @staticmethod
    async def list_members(
        session: AsyncSession,
        workspace_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[MemberRead]:
        await WorkspaceService.require_permission(
            session, workspace_id, actor_user_id, Permission.MEMBERS_READ
        )
        stmt = (
            select(WorkspaceMembership, User, Role)
            .join(User, User.id == WorkspaceMembership.user_id)
            .join(Role, Role.id == WorkspaceMembership.role_id)
            .where(WorkspaceMembership.workspace_id == workspace_id)
            .order_by(WorkspaceMembership.created_at.asc())
            .limit(limit)
            .offset(offset)
        )
        rows = (await session.execute(stmt)).all()
        return [
            MemberRead(
                user_id=user.id,
                email=user.email,
                username=user.username,
                full_name=user.full_name,
                role_name=role.name,
                created_at=membership.created_at,
            )
            for membership, user, role in rows
        ]

    @staticmethod
    async def add_member(
        session: AsyncSession,
        workspace_id: uuid.UUID,
        payload: MemberAddRequest,
        actor_user_id: uuid.UUID,
    ) -> MemberRead:
        actor_role = await WorkspaceService.require_permission(
            session, workspace_id, actor_user_id, Permission.MEMBERS_MANAGE
        )
        if payload.role_name == "owner" and actor_role.lower() != "owner":
            raise AuthorizationError("Only a workspace owner can assign the owner role")

        roles = await WorkspaceService.ensure_canonical_roles(session)
        user_stmt = (
            select(User).where(User.id == payload.user_id)
            if payload.user_id is not None
            else select(User).where(User.email == str(payload.email).strip().lower())
        )
        target_user = (await session.execute(user_stmt)).scalar_one_or_none()
        if target_user is None or not target_user.is_active:
            raise NotFoundError("Target user not found")

        membership = WorkspaceMembership(
            workspace_id=workspace_id,
            user_id=target_user.id,
            role_id=roles[payload.role_name].id,
        )
        session.add(membership)
        try:
            await session.flush()
        except IntegrityError as exc:
            raise ConflictError("User is already a member of this workspace") from exc

        session.add(
            AuditLog(
                workspace_id=workspace_id,
                actor_user_id=actor_user_id,
                action="member_added",
                resource_type="workspace_membership",
                resource_id=membership.id,
                details={"target_user_id": str(target_user.id), "role": payload.role_name},
            )
        )
        await session.flush()
        return MemberRead(
            user_id=target_user.id,
            email=target_user.email,
            username=target_user.username,
            full_name=target_user.full_name,
            role_name=payload.role_name,
            created_at=membership.created_at,
        )

    @staticmethod
    async def update_member_role(
        session: AsyncSession,
        workspace_id: uuid.UUID,
        target_user_id: uuid.UUID,
        payload: MemberUpdateRequest,
        actor_user_id: uuid.UUID,
    ) -> MemberRead:
        actor_role = await WorkspaceService.require_permission(
            session, workspace_id, actor_user_id, Permission.MEMBERS_MANAGE
        )
        if target_user_id == actor_user_id:
            raise AuthorizationError("Users cannot modify their own workspace role")
        if payload.role_name == "owner" and actor_role.lower() != "owner":
            raise AuthorizationError("Only a workspace owner can assign the owner role")

        row = (
            await session.execute(
                select(WorkspaceMembership, User, Role)
                .join(User, User.id == WorkspaceMembership.user_id)
                .join(Role, Role.id == WorkspaceMembership.role_id)
                .where(
                    WorkspaceMembership.workspace_id == workspace_id,
                    WorkspaceMembership.user_id == target_user_id,
                )
            )
        ).one_or_none()
        if row is None:
            raise NotFoundError("Workspace member not found")
        membership, target_user, current_role = row

        if current_role.name.lower() == "owner":
            if actor_role.lower() != "owner":
                raise AuthorizationError("Only a workspace owner can modify another owner")
            if payload.role_name != "owner":
                await WorkspaceService._ensure_not_last_owner(session, workspace_id)

        roles = await WorkspaceService.ensure_canonical_roles(session)
        membership.role_id = roles[payload.role_name].id
        session.add(
            AuditLog(
                workspace_id=workspace_id,
                actor_user_id=actor_user_id,
                action="member_role_updated",
                resource_type="workspace_membership",
                resource_id=membership.id,
                details={
                    "target_user_id": str(target_user_id),
                    "old_role": current_role.name,
                    "new_role": payload.role_name,
                },
            )
        )
        await session.flush()
        return MemberRead(
            user_id=target_user.id,
            email=target_user.email,
            username=target_user.username,
            full_name=target_user.full_name,
            role_name=payload.role_name,
            created_at=membership.created_at,
        )

    @staticmethod
    async def remove_member(
        session: AsyncSession,
        workspace_id: uuid.UUID,
        target_user_id: uuid.UUID,
        actor_user_id: uuid.UUID,
    ) -> None:
        actor_role = await WorkspaceService.require_permission(
            session, workspace_id, actor_user_id, Permission.MEMBERS_MANAGE
        )
        row = (
            await session.execute(
                select(WorkspaceMembership, Role)
                .join(Role, Role.id == WorkspaceMembership.role_id)
                .where(
                    WorkspaceMembership.workspace_id == workspace_id,
                    WorkspaceMembership.user_id == target_user_id,
                )
            )
        ).one_or_none()
        if row is None:
            raise NotFoundError("Workspace member not found")
        membership, current_role = row

        if current_role.name.lower() == "owner":
            if actor_role.lower() != "owner":
                raise AuthorizationError("Only a workspace owner can remove an owner")
            await WorkspaceService._ensure_not_last_owner(session, workspace_id)

        await session.delete(membership)
        session.add(
            AuditLog(
                workspace_id=workspace_id,
                actor_user_id=actor_user_id,
                action="member_removed",
                resource_type="workspace_membership",
                resource_id=membership.id,
                details={"target_user_id": str(target_user_id), "role": current_role.name},
            )
        )
        await session.flush()

    @staticmethod
    async def _ensure_not_last_owner(session: AsyncSession, workspace_id: uuid.UUID) -> None:
        owner_count = (
            await session.execute(
                select(func.count(WorkspaceMembership.id))
                .join(Role, Role.id == WorkspaceMembership.role_id)
                .where(
                    WorkspaceMembership.workspace_id == workspace_id,
                    func.lower(Role.name) == "owner",
                )
            )
        ).scalar_one()
        if int(owner_count) <= 1:
            raise ConflictError("Cannot remove or demote the last workspace owner")
