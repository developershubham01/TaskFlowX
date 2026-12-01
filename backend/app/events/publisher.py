"""Transactional lifecycle event emitter using atomic per-stream sequence cursors."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.redaction import sanitize_payload
from app.db.base import utc_now
from app.db.models import (
    ExecutionEvent,
    Notification,
    OutboxStatus,
    StreamCursor,
    WorkspaceMembership,
)
from app.events.schemas import LifecycleEventType

_NOTIFIABLE_EVENTS: dict[str, tuple[str, str]] = {
    "workflow.completed": ("success", "Workflow run succeeded"),
    "workflow.failed": ("error", "Workflow run failed"),
    "task.retry_scheduled": ("warning", "Task retry scheduled"),
    "schedule.triggered": ("info", "Cron schedule triggered"),
}


async def emit_lifecycle_event(
    session: AsyncSession,
    *,
    event_type: LifecycleEventType,
    stream_key: str,
    workspace_id: uuid.UUID | None = None,
    workflow_id: uuid.UUID | None = None,
    workflow_run_id: uuid.UUID | None = None,
    task_run_id: uuid.UUID | None = None,
    task_attempt_id: uuid.UUID | None = None,
    worker_id: str | None = None,
    payload: dict[str, Any] | None = None,
    created_at: datetime | None = None,
) -> ExecutionEvent:
    """Allocate a monotonic per-stream sequence and persist ExecutionEvent in the same TX."""
    now_utc = created_at or utc_now()
    seq_stmt = (
        pg_insert(StreamCursor)
        .values(stream_key=stream_key, last_sequence=1, updated_at=now_utc)
        .on_conflict_do_update(
            index_elements=["stream_key"],
            set_={
                "last_sequence": StreamCursor.last_sequence + 1,
                "updated_at": now_utc,
            },
        )
        .returning(StreamCursor.last_sequence)
    )
    sequence = int((await session.execute(seq_stmt)).scalar_one())

    safe_payload = sanitize_payload(payload or {})
    assert isinstance(safe_payload, dict)

    ev = ExecutionEvent(
        id=uuid.uuid4(),
        event_type=event_type,
        schema_version="1.0",
        stream_key=stream_key,
        sequence=sequence,
        workspace_id=workspace_id,
        workflow_id=workflow_id,
        workflow_run_id=workflow_run_id,
        task_run_id=task_run_id,
        task_attempt_id=task_attempt_id,
        worker_id=worker_id,
        payload=safe_payload,
        relay_status=OutboxStatus.PENDING,
        available_at=now_utc,
        attempts=0,
        created_at=now_utc,
    )
    session.add(ev)

    if workspace_id is not None and event_type in _NOTIFIABLE_EVENTS:
        severity, title = _NOTIFIABLE_EVENTS[event_type]
        node_key = safe_payload.get("node_key")
        if event_type == "task.retry_scheduled" and isinstance(node_key, str):
            title = f"Task retrying: {node_key}"
        desc = safe_payload.get("message")
        if not isinstance(desc, str) or not desc:
            desc = (
                f"Run {str(workflow_run_id)[:8]} ({event_type})" if workflow_run_id else event_type
            )
        member_ids = (
            (
                await session.execute(
                    select(WorkspaceMembership.user_id).where(
                        WorkspaceMembership.workspace_id == workspace_id
                    )
                )
            )
            .scalars()
            .all()
        )
        if member_ids:
            rows = [
                {
                    "id": uuid.uuid4(),
                    "user_id": uid,
                    "workspace_id": workspace_id,
                    "workflow_run_id": workflow_run_id,
                    "event_id": ev.id,
                    "event_type": event_type,
                    "severity": severity,
                    "title": title[:200],
                    "description": desc[:500],
                    "is_read": False,
                    "created_at": now_utc,
                }
                for uid in member_ids
            ]
            await session.execute(
                pg_insert(Notification)
                .values(rows)
                .on_conflict_do_nothing(constraint="uq_notifications_user_event")
            )

    return ev
