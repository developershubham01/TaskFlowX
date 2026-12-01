"""Cron schedule management REST endpoints."""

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
from app.db.models import User, WorkflowSchedule
from app.schemas.run import ScheduleCreateRequest, ScheduleRead, ScheduleUpdateRequest
from app.services.schedule_service import ScheduleService
from app.services.workflow_service import WorkflowService
from app.services.workspace_service import WorkspaceService

router = APIRouter(prefix="/api/v1", tags=["schedules"])


@router.post(
    "/workflows/{workflow_id}/schedules",
    response_model=ScheduleRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_schedule(
    workflow_id: uuid.UUID,
    payload: ScheduleCreateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ScheduleRead:
    wf = await WorkflowService.get_workflow_by_id(session, workflow_id)
    await WorkspaceService.require_permission(
        session, wf.workspace_id, current_user.id, Permission.SCHEDULES_MANAGE
    )
    schedule = await ScheduleService.create_schedule(
        session, wf, payload, actor_user_id=current_user.id
    )
    return ScheduleRead.model_validate(schedule)


@router.get("/workflows/{workflow_id}/schedules", response_model=list[ScheduleRead])
async def list_schedules(
    workflow_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[ScheduleRead]:
    wf = await WorkflowService.get_workflow_by_id(session, workflow_id)
    await WorkspaceService.require_permission(
        session, wf.workspace_id, current_user.id, Permission.SCHEDULES_READ
    )
    items = await ScheduleService.list_schedules(
        session, wf.workspace_id, wf.id, limit=limit, offset=offset
    )
    return [ScheduleRead.model_validate(s) for s in items]


@router.get("/workspaces/{workspace_id}/schedules", response_model=list[ScheduleRead])
async def list_workspace_schedules(
    workspace_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    _: Annotated[str, Depends(require_workspace_permission(Permission.SCHEDULES_READ))],
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[ScheduleRead]:
    stmt = (
        select(WorkflowSchedule)
        .where(WorkflowSchedule.workspace_id == workspace_id)
        .order_by(WorkflowSchedule.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    items = list((await session.execute(stmt)).scalars().all())
    return [ScheduleRead.model_validate(s) for s in items]


@router.patch("/schedules/{schedule_id}", response_model=ScheduleRead)
async def update_schedule(
    schedule_id: uuid.UUID,
    payload: ScheduleUpdateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ScheduleRead:
    schedule = await ScheduleService.get_schedule_by_id(session, schedule_id)
    await WorkspaceService.require_permission(
        session, schedule.workspace_id, current_user.id, Permission.SCHEDULES_MANAGE
    )
    updated = await ScheduleService.update_schedule(
        session, schedule, payload, actor_user_id=current_user.id
    )
    return ScheduleRead.model_validate(updated)


@router.delete("/schedules/{schedule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_schedule(
    schedule_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> None:
    schedule = await ScheduleService.get_schedule_by_id(session, schedule_id)
    await WorkspaceService.require_permission(
        session, schedule.workspace_id, current_user.id, Permission.SCHEDULES_MANAGE
    )
    await ScheduleService.delete_schedule(session, schedule, actor_user_id=current_user.id)


@router.post("/schedules/{schedule_id}/pause", response_model=ScheduleRead)
async def pause_schedule(
    schedule_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ScheduleRead:
    schedule = await ScheduleService.get_schedule_by_id(session, schedule_id)
    await WorkspaceService.require_permission(
        session, schedule.workspace_id, current_user.id, Permission.SCHEDULES_MANAGE
    )
    updated = await ScheduleService.set_enabled(
        session, schedule, enabled=False, actor_user_id=current_user.id
    )
    return ScheduleRead.model_validate(updated)


@router.post("/schedules/{schedule_id}/resume", response_model=ScheduleRead)
async def resume_schedule(
    schedule_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ScheduleRead:
    schedule = await ScheduleService.get_schedule_by_id(session, schedule_id)
    await WorkspaceService.require_permission(
        session, schedule.workspace_id, current_user.id, Permission.SCHEDULES_MANAGE
    )
    updated = await ScheduleService.set_enabled(
        session, schedule, enabled=True, actor_user_id=current_user.id
    )
    return ScheduleRead.model_validate(updated)
