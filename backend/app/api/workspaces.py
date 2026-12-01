"""Workspace and membership REST endpoints (/api/v1/workspaces/*)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import (
    get_current_user,
    get_db_session,
    require_workspace_permission,
)
from app.core.rbac import Permission
from app.db.models import AuditLog, User
from app.schemas.workspace import (
    AuditLogRead,
    MemberAddRequest,
    MemberRead,
    MemberUpdateRequest,
    WorkspaceCreate,
    WorkspaceRead,
    WorkspaceUpdate,
)
from app.services.workspace_service import WorkspaceService

router = APIRouter(prefix="/api/v1/workspaces", tags=["workspaces"])


@router.post("", response_model=WorkspaceRead, status_code=status.HTTP_201_CREATED)
async def create_workspace(
    payload: WorkspaceCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> WorkspaceRead:
    ws = await WorkspaceService.create_workspace(session, payload, current_user.id)
    return WorkspaceRead.model_validate(ws)


@router.get("", response_model=list[WorkspaceRead])
async def list_workspaces(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[WorkspaceRead]:
    items = await WorkspaceService.list_workspaces(
        session, current_user.id, limit=limit, offset=offset
    )
    return [WorkspaceRead.model_validate(w) for w in items]


@router.get("/{workspace_id}", response_model=WorkspaceRead)
async def get_workspace(
    workspace_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> WorkspaceRead:
    ws = await WorkspaceService.get_workspace(session, workspace_id, current_user.id)
    return WorkspaceRead.model_validate(ws)


@router.patch("/{workspace_id}", response_model=WorkspaceRead)
async def update_workspace(
    workspace_id: uuid.UUID,
    payload: WorkspaceUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> WorkspaceRead:
    ws = await WorkspaceService.update_workspace(session, workspace_id, payload, current_user.id)
    return WorkspaceRead.model_validate(ws)


@router.delete("/{workspace_id}", status_code=status.HTTP_204_NO_CONTENT)
async def archive_workspace(
    workspace_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> None:
    await WorkspaceService.archive_workspace(session, workspace_id, current_user.id)


@router.get("/{workspace_id}/members", response_model=list[MemberRead])
async def list_members(
    workspace_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[MemberRead]:
    return await WorkspaceService.list_members(
        session, workspace_id, current_user.id, limit=limit, offset=offset
    )


@router.post(
    "/{workspace_id}/members", response_model=MemberRead, status_code=status.HTTP_201_CREATED
)
async def add_member(
    workspace_id: uuid.UUID,
    payload: MemberAddRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> MemberRead:
    return await WorkspaceService.add_member(session, workspace_id, payload, current_user.id)


@router.patch("/{workspace_id}/members/{user_id}", response_model=MemberRead)
async def update_member_role(
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    payload: MemberUpdateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> MemberRead:
    return await WorkspaceService.update_member_role(
        session, workspace_id, user_id, payload, current_user.id
    )


@router.delete("/{workspace_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_member(
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> None:
    await WorkspaceService.remove_member(session, workspace_id, user_id, current_user.id)


@router.get("/{workspace_id}/audit-logs", response_model=list[AuditLogRead])
async def list_audit_logs(
    workspace_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    _: Annotated[str, Depends(require_workspace_permission(Permission.AUDIT_READ))],
    action: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[AuditLogRead]:
    stmt = select(AuditLog).where(AuditLog.workspace_id == workspace_id)
    if action:
        stmt = stmt.where(AuditLog.action.ilike(f"%{action.strip()}%"))
    stmt = stmt.order_by(AuditLog.created_at.desc()).limit(limit).offset(offset)
    logs = list((await session.execute(stmt)).scalars().all())
    return [AuditLogRead.model_validate(item) for item in logs]
