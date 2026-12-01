"""Pydantic schemas for durable execution lifecycle events."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

LifecycleEventType = Literal[
    "workflow.created",
    "workflow.published",
    "workflow.started",
    "workflow.completed",
    "workflow.failed",
    "workflow.cancelled",
    "task.pending",
    "task.queued",
    "task.started",
    "task.succeeded",
    "task.failed",
    "task.retry_scheduled",
    "task.cancelled",
    "task.skipped",
    "worker.online",
    "worker.offline",
    "worker.busy",
    "worker.draining",
    "log.created",
    "schedule.triggered",
    "dispatcher.error",
]


class LifecycleEventMessage(BaseModel):
    """Canonical serialized execution lifecycle event."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    event_type: str
    schema_version: str = "1.0"
    stream_key: str
    sequence: int = Field(ge=1)
    workspace_id: uuid.UUID | None = None
    workflow_id: uuid.UUID | None = None
    workflow_run_id: uuid.UUID | None = None
    task_run_id: uuid.UUID | None = None
    task_attempt_id: uuid.UUID | None = None
    worker_id: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
