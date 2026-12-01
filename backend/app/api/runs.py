"""Workflow execution request and run inspection REST endpoints."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import (
    get_current_user,
    get_db_session,
    require_workspace_permission,
)
from app.core.rbac import Permission
from app.db.models import TaskAttempt, TaskRun, TriggerType, User, WorkflowRun, WorkflowRunState
from app.schemas.run import (
    RunCreateRequest,
    TaskAttemptRead,
    TaskExecutionLogRead,
    TaskRunRead,
    WorkflowRunDetailRead,
    WorkflowRunRead,
)
from app.services.run_service import RunService
from app.services.workflow_service import WorkflowService
from app.services.workspace_service import WorkspaceService

router = APIRouter(prefix="/api/v1", tags=["runs"])


@router.post(
    "/workflows/{workflow_id}/runs",
    response_model=WorkflowRunRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_run(
    workflow_id: uuid.UUID,
    response: Response,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    payload: RunCreateRequest | None = None,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key", max_length=128)] = None,
) -> WorkflowRunRead:
    wf = await WorkflowService.get_workflow_by_id(session, workflow_id)
    await WorkspaceService.require_permission(
        session, wf.workspace_id, current_user.id, Permission.RUNS_CREATE
    )
    run, replayed = await RunService.create_run(
        session,
        wf,
        payload or RunCreateRequest(),
        idempotency_key=idempotency_key,
        actor_user_id=current_user.id,
    )
    if replayed:
        response.status_code = status.HTTP_200_OK
    return WorkflowRunRead.model_validate(run)


@router.get("/workflows/{workflow_id}/runs", response_model=list[WorkflowRunRead])
async def list_workflow_runs(
    workflow_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    state: Annotated[WorkflowRunState | None, Query()] = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[WorkflowRunRead]:
    wf = await WorkflowService.get_workflow_by_id(session, workflow_id)
    await WorkspaceService.require_permission(
        session, wf.workspace_id, current_user.id, Permission.RUNS_READ
    )
    runs = await RunService.list_runs(
        session, wf.workspace_id, wf.id, state=state, limit=limit, offset=offset
    )
    return [WorkflowRunRead.model_validate(r) for r in runs]


@router.get("/runs/{run_id}", response_model=WorkflowRunDetailRead)
async def get_run(
    run_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> WorkflowRunDetailRead:
    run = await RunService.get_run_by_id(session, run_id)
    await WorkspaceService.require_permission(
        session, run.workspace_id, current_user.id, Permission.RUNS_READ
    )
    return WorkflowRunDetailRead.model_validate(run)


@router.get("/runs/{run_id}/tasks", response_model=list[TaskRunRead])
async def list_run_tasks(
    run_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> list[TaskRunRead]:
    run = await RunService.get_run_by_id(session, run_id)
    await WorkspaceService.require_permission(
        session, run.workspace_id, current_user.id, Permission.RUNS_READ
    )
    tasks = await RunService.list_run_tasks(session, run.id, limit=limit, offset=offset)
    return [TaskRunRead.model_validate(t) for t in tasks]


@router.get("/runs/{run_id}/logs", response_model=list[TaskExecutionLogRead])
async def list_run_logs(
    run_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    after_seq: int = Query(default=0, ge=0),
    level: str | None = Query(default=None, max_length=16),
    search: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=200, ge=1, le=500),
) -> list[TaskExecutionLogRead]:
    run = await RunService.get_run_by_id(session, run_id)
    await WorkspaceService.require_permission(
        session, run.workspace_id, current_user.id, Permission.LOGS_READ
    )
    logs = await RunService.list_run_logs(
        session, run.id, after_seq=after_seq, level=level, search=search, limit=limit
    )
    return [TaskExecutionLogRead.model_validate(item) for item in logs]


@router.post("/runs/{run_id}/cancel", response_model=WorkflowRunRead)
async def cancel_run(
    run_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> WorkflowRunRead:
    run = await RunService.get_run_by_id(session, run_id)
    await WorkspaceService.require_permission(
        session, run.workspace_id, current_user.id, Permission.RUNS_CANCEL
    )
    updated = await RunService.cancel_run(session, run, actor_user_id=current_user.id)
    return WorkflowRunRead.model_validate(updated)


@router.get("/workspaces/{workspace_id}/runs", response_model=list[WorkflowRunRead])
async def list_workspace_runs(
    workspace_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    _: Annotated[str, Depends(require_workspace_permission(Permission.RUNS_READ))],
    state: Annotated[WorkflowRunState | None, Query()] = None,
    workflow_id: Annotated[uuid.UUID | None, Query()] = None,
    trigger_type: Annotated[TriggerType | None, Query()] = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[WorkflowRunRead]:
    stmt = select(WorkflowRun).where(WorkflowRun.workspace_id == workspace_id)
    if state is not None:
        stmt = stmt.where(WorkflowRun.state == state)
    if workflow_id is not None:
        stmt = stmt.where(WorkflowRun.workflow_id == workflow_id)
    if trigger_type is not None:
        stmt = stmt.where(WorkflowRun.trigger_type == trigger_type)
    stmt = stmt.order_by(WorkflowRun.created_at.desc()).limit(limit).offset(offset)
    runs = list((await session.execute(stmt)).scalars().all())
    return [WorkflowRunRead.model_validate(r) for r in runs]


@router.get("/runs/{run_id}/attempts", response_model=list[TaskAttemptRead])
async def list_run_attempts(
    run_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[TaskAttemptRead]:
    run = await RunService.get_run_by_id(session, run_id)
    await WorkspaceService.require_permission(
        session, run.workspace_id, current_user.id, Permission.RUNS_READ
    )
    stmt = (
        select(TaskAttempt)
        .join(TaskRun, TaskAttempt.task_run_id == TaskRun.id)
        .where(TaskRun.workflow_run_id == run.id)
        .order_by(TaskAttempt.started_at.asc(), TaskAttempt.attempt_number.asc())
    )
    attempts = list((await session.execute(stmt)).scalars().all())
    return [
        TaskAttemptRead(
            id=a.id,
            task_run_id=a.task_run_id,
            worker_id=a.worker_instance_id,
            attempt_number=a.attempt_number,
            state=a.outcome.value if hasattr(a.outcome, "value") else str(a.outcome),
            fence_token=a.fence_token,
            started_at=a.started_at,
            finished_at=a.finished_at,
            lease_expires_at=a.lease_expires_at,
            error_summary=a.error_message,
        )
        for a in attempts
    ]
