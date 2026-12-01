"""Monitoring, event replay, and execution snapshot REST endpoints."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import case, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import (
    get_app_settings,
    get_current_user,
    get_db_session,
    require_workspace_permission,
)
from app.api.ws import _require_admin_for_workers
from app.core.config import Settings
from app.core.rbac import Permission
from app.db.base import utc_now
from app.db.models import (
    DeadLetterEvent,
    ExecutionEvent,
    Notification,
    OutboxEvent,
    OutboxStatus,
    SchedulerInstance,
    TaskRun,
    TaskRunState,
    User,
    WorkerInstance,
    WorkerStatus,
    Workflow,
    WorkflowRun,
    WorkflowRunState,
    WorkspaceMembership,
)
from app.events.schemas import LifecycleEventMessage
from app.schemas.run import TaskRunRead, WorkflowRunRead
from app.services.run_service import RunService
from app.services.workspace_service import WorkspaceService

router = APIRouter(prefix="/api/v1", tags=["monitoring"])


class EventReplayResponse(BaseModel):
    run_id: uuid.UUID
    after_seq: int
    last_seq: int
    resync_required: bool = False
    events: list[LifecycleEventMessage] = Field(default_factory=list)


class RunSnapshotResponse(BaseModel):
    run: WorkflowRunRead
    task_runs: list[TaskRunRead]
    last_event_seq: int


@router.get("/runs/{run_id}/events", response_model=EventReplayResponse)
async def replay_run_events(
    run_id: uuid.UUID,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    after_seq: int = Query(default=0, ge=0),
    limit: int = Query(default=200, ge=1, le=500),
) -> EventReplayResponse:
    run = await RunService.get_run_by_id(session, run_id)
    await WorkspaceService.require_permission(
        session, run.workspace_id, current_user.id, Permission.RUNS_READ
    )
    request.app.state.metrics.ws_replay_requests_total.inc()

    retention_cutoff = utc_now() - timedelta(hours=settings.event_retention_hours)
    min_seq_row = (
        await session.execute(
            select(func.min(ExecutionEvent.sequence)).where(
                ExecutionEvent.workflow_run_id == run.id,
                ExecutionEvent.created_at >= retention_cutoff,
            )
        )
    ).scalar_one_or_none()

    resync_required = False
    if after_seq > 0 and min_seq_row is not None and after_seq < int(min_seq_row) - 1:
        resync_required = True

    stmt = (
        select(ExecutionEvent)
        .where(
            ExecutionEvent.workflow_run_id == run.id,
            ExecutionEvent.sequence > after_seq,
            ExecutionEvent.created_at >= retention_cutoff,
        )
        .order_by(ExecutionEvent.sequence.asc())
        .limit(limit)
    )
    rows = list((await session.execute(stmt)).scalars().all())
    events = [LifecycleEventMessage.model_validate(r) for r in rows]
    last_seq = events[-1].sequence if events else after_seq
    return EventReplayResponse(
        run_id=run.id,
        after_seq=after_seq,
        last_seq=last_seq,
        resync_required=resync_required,
        events=events,
    )


@router.get("/runs/{run_id}/snapshot", response_model=RunSnapshotResponse)
async def get_run_snapshot(
    run_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> RunSnapshotResponse:
    run = await RunService.get_run_by_id(session, run_id)
    await WorkspaceService.require_permission(
        session, run.workspace_id, current_user.id, Permission.RUNS_READ
    )
    max_seq = (
        await session.execute(
            select(func.coalesce(func.max(ExecutionEvent.sequence), 0)).where(
                ExecutionEvent.workflow_run_id == run.id
            )
        )
    ).scalar_one()
    return RunSnapshotResponse(
        run=WorkflowRunRead.model_validate(run),
        task_runs=[TaskRunRead.model_validate(t) for t in run.task_runs],
        last_event_seq=int(max_seq),
    )


@router.get("/monitoring/overview")
async def monitoring_overview(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    ws_ids = list(
        (
            await session.execute(
                select(WorkspaceMembership.workspace_id).where(
                    WorkspaceMembership.user_id == current_user.id
                )
            )
        )
        .scalars()
        .all()
    )
    if not ws_ids:
        return {"runs": {}, "tasks": {}, "workspaces_count": 0}

    run_counts = dict(
        (
            await session.execute(
                select(WorkflowRun.state, func.count(WorkflowRun.id))
                .where(WorkflowRun.workspace_id.in_(ws_ids))
                .group_by(WorkflowRun.state)
            )
        ).all()
    )
    task_counts = dict(
        (
            await session.execute(
                select(TaskRun.state, func.count(TaskRun.id))
                .where(TaskRun.workspace_id.in_(ws_ids))
                .group_by(TaskRun.state)
            )
        ).all()
    )
    return {
        "workspaces_count": len(ws_ids),
        "runs": {str(k.value if hasattr(k, "value") else k): int(v) for k, v in run_counts.items()},
        "tasks": {
            str(k.value if hasattr(k, "value") else k): int(v) for k, v in task_counts.items()
        },
    }


@router.get("/monitoring/workspaces/{workspace_id}")
async def monitoring_workspace(
    workspace_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    _: Annotated[str, Depends(require_workspace_permission(Permission.WORKSPACE_READ))],
) -> dict[str, Any]:
    wf_count = (
        await session.execute(
            select(func.count(Workflow.id)).where(
                Workflow.workspace_id == workspace_id, Workflow.is_active.is_(True)
            )
        )
    ).scalar_one()
    run_rows = (
        await session.execute(
            select(WorkflowRun.state, func.count(WorkflowRun.id))
            .where(WorkflowRun.workspace_id == workspace_id)
            .group_by(WorkflowRun.state)
        )
    ).all()
    runs_by_state = {str(k.value if hasattr(k, "value") else k): int(v) for k, v in run_rows}
    total_runs = sum(runs_by_state.values())
    succeeded = runs_by_state.get(WorkflowRunState.SUCCEEDED.value, 0)
    success_rate = round((succeeded / total_runs) * 100.0, 2) if total_runs > 0 else 0.0
    return {
        "workspace_id": str(workspace_id),
        "active_workflows": int(wf_count),
        "total_runs": total_runs,
        "runs_by_state": runs_by_state,
        "success_rate_percent": success_rate,
    }


@router.get("/monitoring/workers")
async def monitoring_workers(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[dict[str, Any]]:
    await _require_admin_for_workers(session, current_user)
    workers = list(
        (
            await session.execute(
                select(WorkerInstance).order_by(WorkerInstance.last_heartbeat_at.desc()).limit(100)
            )
        )
        .scalars()
        .all()
    )
    return [
        {
            "id": str(w.id),
            "worker_key": w.worker_key,
            "hostname": w.hostname,
            "worker_version": w.worker_version,
            "status": w.status.value,
            "max_concurrency": w.max_concurrency,
            "active_tasks": w.active_tasks,
            "last_heartbeat_at": w.last_heartbeat_at.isoformat(),
        }
        for w in workers
    ]


@router.get("/monitoring/queues")
async def monitoring_queues(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    await _require_admin_for_workers(session, current_user)
    queued_by_priority = dict(
        (
            await session.execute(
                select(TaskRun.priority, func.count(TaskRun.id))
                .where(TaskRun.state == TaskRunState.QUEUED)
                .group_by(TaskRun.priority)
            )
        ).all()
    )
    dlq_count = (await session.execute(select(func.count(DeadLetterEvent.id)))).scalar_one()
    return {
        "queued_by_priority": {
            str(k.value if hasattr(k, "value") else k): int(v)
            for k, v in queued_by_priority.items()
        },
        "dead_letter_events": int(dlq_count),
    }


@router.get("/monitoring/scheduler")
async def monitoring_scheduler(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[dict[str, Any]]:
    await _require_admin_for_workers(session, current_user)
    instances = list(
        (
            await session.execute(
                select(SchedulerInstance)
                .order_by(SchedulerInstance.last_heartbeat_at.desc())
                .limit(50)
            )
        )
        .scalars()
        .all()
    )
    return [
        {
            "instance_id": s.instance_id,
            "hostname": s.hostname,
            "status": s.status.value,
            "last_heartbeat_at": s.last_heartbeat_at.isoformat(),
            "metrics_snapshot": s.metrics_snapshot,
        }
        for s in instances
    ]


@router.get("/monitoring/dispatcher")
async def monitoring_dispatcher(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    await _require_admin_for_workers(session, current_user)
    outbox_counts = dict(
        (
            await session.execute(
                select(OutboxEvent.status, func.count(OutboxEvent.id)).group_by(OutboxEvent.status)
            )
        ).all()
    )
    online_workers = (
        await session.execute(
            select(func.count(WorkerInstance.id)).where(
                WorkerInstance.status != WorkerStatus.OFFLINE
            )
        )
    ).scalar_one()
    return {
        "outbox_by_status": {
            str(k.value if hasattr(k, "value") else k): int(v) for k, v in outbox_counts.items()
        },
        "pending_outbox": int(outbox_counts.get(OutboxStatus.PENDING, 0)),
        "online_workers": int(online_workers),
    }


@router.get("/workspaces/{workspace_id}/analytics")
async def workspace_analytics(
    workspace_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    _: Annotated[str, Depends(require_workspace_permission(Permission.RUNS_READ))],
    range_key: Literal["24h", "7d", "30d", "90d", "all"] = Query(default="7d", alias="range"),
    granularity: Literal["hour", "day"] = Query(default="day"),
) -> dict[str, Any]:
    """Server-side time-bucketed analytics across all historical runs in the selected range."""
    now = utc_now()
    hours_map = {"24h": 24, "7d": 24 * 7, "30d": 24 * 30, "90d": 24 * 90}
    cutoff = now - timedelta(hours=hours_map[range_key]) if range_key in hours_map else None

    base_filter = [WorkflowRun.workspace_id == workspace_id]
    if cutoff is not None:
        base_filter.append(WorkflowRun.created_at >= cutoff)

    bucket_expr = func.date_trunc(granularity, WorkflowRun.created_at)
    bucket_rows = (
        await session.execute(
            select(
                bucket_expr.label("bucket"),
                func.count(WorkflowRun.id).label("total"),
                func.sum(case((WorkflowRun.state == WorkflowRunState.SUCCEEDED, 1), else_=0)).label(
                    "succeeded"
                ),
                func.sum(case((WorkflowRun.state == WorkflowRunState.FAILED, 1), else_=0)).label(
                    "failed"
                ),
                func.sum(case((WorkflowRun.state == WorkflowRunState.CANCELLED, 1), else_=0)).label(
                    "cancelled"
                ),
            )
            .where(*base_filter)
            .group_by(bucket_expr)
            .order_by(bucket_expr.asc())
        )
    ).all()

    buckets = [
        {
            "bucket": (
                row.bucket.isoformat() if hasattr(row.bucket, "isoformat") else str(row.bucket)
            ),
            "total": int(row.total or 0),
            "succeeded": int(row.succeeded or 0),
            "failed": int(row.failed or 0),
            "cancelled": int(row.cancelled or 0),
            "other": max(
                0,
                int(row.total or 0)
                - int(row.succeeded or 0)
                - int(row.failed or 0)
                - int(row.cancelled or 0),
            ),
        }
        for row in bucket_rows
    ]

    duration_sec = func.extract("epoch", WorkflowRun.finished_at - WorkflowRun.started_at)
    summary_row = (
        await session.execute(
            select(
                func.count(WorkflowRun.id).label("total"),
                func.sum(case((WorkflowRun.state == WorkflowRunState.SUCCEEDED, 1), else_=0)).label(
                    "succeeded"
                ),
                func.sum(case((WorkflowRun.state == WorkflowRunState.FAILED, 1), else_=0)).label(
                    "failed"
                ),
                func.sum(case((WorkflowRun.state == WorkflowRunState.CANCELLED, 1), else_=0)).label(
                    "cancelled"
                ),
                func.avg(duration_sec).label("avg_dur"),
                func.percentile_cont(0.5).within_group(duration_sec).label("p50_dur"),
                func.percentile_cont(0.95).within_group(duration_sec).label("p95_dur"),
            ).where(*base_filter)
        )
    ).one()

    trigger_rows = (
        await session.execute(
            select(WorkflowRun.trigger_type, func.count(WorkflowRun.id))
            .where(*base_filter)
            .group_by(WorkflowRun.trigger_type)
        )
    ).all()
    trigger_counts = {str(k.value if hasattr(k, "value") else k): int(v) for k, v in trigger_rows}

    task_filter = [TaskRun.workspace_id == workspace_id]
    if cutoff is not None:
        task_filter.append(TaskRun.created_at >= cutoff)
    task_summary = (
        await session.execute(
            select(
                func.count(TaskRun.id).label("total_tasks"),
                func.sum(case((TaskRun.state == TaskRunState.SUCCEEDED, 1), else_=0)).label(
                    "succeeded_tasks"
                ),
                func.sum(func.greatest(TaskRun.attempt_count - 1, 0)).label("total_retries"),
            ).where(*task_filter)
        )
    ).one()

    total_runs = int(summary_row.total or 0)
    succeeded = int(summary_row.succeeded or 0)
    return {
        "workspace_id": str(workspace_id),
        "range": range_key,
        "granularity": granularity,
        "total_runs": total_runs,
        "succeeded": succeeded,
        "failed": int(summary_row.failed or 0),
        "cancelled": int(summary_row.cancelled or 0),
        "success_rate_percent": (
            round((succeeded / total_runs) * 100.0, 2) if total_runs > 0 else 0.0
        ),
        "avg_duration_seconds": (
            round(float(summary_row.avg_dur), 2) if summary_row.avg_dur is not None else None
        ),
        "p50_duration_seconds": (
            round(float(summary_row.p50_dur), 2) if summary_row.p50_dur is not None else None
        ),
        "p95_duration_seconds": (
            round(float(summary_row.p95_dur), 2) if summary_row.p95_dur is not None else None
        ),
        "total_tasks": int(task_summary.total_tasks or 0),
        "succeeded_tasks": int(task_summary.succeeded_tasks or 0),
        "total_retries": int(task_summary.total_retries or 0),
        "trigger_counts": trigger_counts,
        "buckets": buckets,
    }


class NotificationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID | None
    workflow_run_id: uuid.UUID | None
    event_id: uuid.UUID | None
    event_type: str
    severity: str
    title: str
    description: str
    is_read: bool
    created_at: Any


@router.get("/notifications", response_model=list[NotificationRead])
async def list_notifications(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    unread_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[NotificationRead]:
    stmt = select(Notification).where(Notification.user_id == current_user.id)
    if unread_only:
        stmt = stmt.where(Notification.is_read.is_(False))
    stmt = stmt.order_by(Notification.created_at.desc()).limit(limit).offset(offset)
    items = list((await session.execute(stmt)).scalars().all())
    return [NotificationRead.model_validate(item) for item in items]


@router.post("/notifications/{notification_id}/read", response_model=NotificationRead)
async def mark_notification_read(
    notification_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> NotificationRead:
    item = (
        await session.execute(
            select(Notification).where(
                Notification.id == notification_id,
                Notification.user_id == current_user.id,
            )
        )
    ).scalar_one_or_none()
    if item is None:
        raise HTTPException(status_code=404, detail="Notification not found")
    if not item.is_read:
        item.is_read = True
        item.read_at = utc_now()
        await session.flush()
        await session.refresh(item)
    return NotificationRead.model_validate(item)


@router.post("/notifications/read-all")
async def mark_all_notifications_read(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, int]:
    res = await session.execute(
        update(Notification)
        .where(Notification.user_id == current_user.id, Notification.is_read.is_(False))
        .values(is_read=True, read_at=utc_now())
    )
    await session.flush()
    return {"updated": int(getattr(res, "rowcount", 0) or 0)}
