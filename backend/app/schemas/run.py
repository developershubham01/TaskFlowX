"""Pydantic schemas for workflow runs, task runs, logs, and cron schedules."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from croniter import croniter
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.db.models import (
    MisfirePolicy,
    TaskPriority,
    TaskRunState,
    TriggerType,
    WorkflowRunState,
)


class RunCreateRequest(BaseModel):
    workflow_version_id: uuid.UUID | None = None
    trigger_payload: dict[str, Any] = Field(default_factory=dict)


class TaskRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    workflow_run_id: uuid.UUID
    task_definition_id: uuid.UUID
    node_key: str
    execution_key: str
    state: TaskRunState
    priority: TaskPriority
    attempt_count: int
    max_attempts: int
    timeout_seconds: int
    next_retry_at: datetime | None
    result_payload: dict[str, Any] | None
    error_summary: str | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime


class TaskAttemptRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    task_run_id: uuid.UUID
    worker_id: uuid.UUID | None
    attempt_number: int
    state: str
    fence_token: uuid.UUID | None = None
    started_at: datetime | None
    finished_at: datetime | None
    lease_expires_at: datetime | None
    error_summary: str | None


class TaskExecutionLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    workflow_run_id: uuid.UUID
    task_run_id: uuid.UUID | None
    sequence: int
    event_type: str
    level: str
    message: str
    payload: dict[str, Any]
    created_at: datetime


class WorkflowRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    workflow_id: uuid.UUID
    workflow_version_id: uuid.UUID
    schedule_id: uuid.UUID | None
    scheduled_for: datetime | None
    trigger_type: TriggerType
    idempotency_key: str | None
    state: WorkflowRunState
    last_event_seq: int
    trigger_payload: dict[str, Any]
    cancel_requested_at: datetime | None
    started_at: datetime | None
    finished_at: datetime | None
    created_by_user_id: uuid.UUID | None
    created_at: datetime


class WorkflowRunDetailRead(WorkflowRunRead):
    task_runs: list[TaskRunRead] = Field(default_factory=list)


def validate_cron_expression(value: str) -> str:
    expr = value.strip()
    if not croniter.is_valid(expr):
        raise ValueError("Invalid cron expression")
    return expr


def validate_iana_timezone(value: str) -> str:
    tz = value.strip()
    try:
        ZoneInfo(tz)
    except (ZoneInfoNotFoundError, KeyError, ValueError) as exc:
        raise ValueError(f"Unknown IANA timezone: {tz}") from exc
    return tz


class ScheduleCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    workflow_version_id: uuid.UUID | None = None
    cron_expression: str = Field(min_length=5, max_length=100)
    timezone: str = Field(default="UTC", min_length=1, max_length=64)
    misfire_policy: MisfirePolicy = MisfirePolicy.FIRE_ONCE
    enabled: bool = True

    @field_validator("cron_expression")
    @classmethod
    def check_cron(cls, value: str) -> str:
        return validate_cron_expression(value)

    @field_validator("timezone")
    @classmethod
    def check_tz(cls, value: str) -> str:
        return validate_iana_timezone(value)


class ScheduleUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    cron_expression: str | None = Field(default=None, min_length=5, max_length=100)
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    misfire_policy: MisfirePolicy | None = None
    enabled: bool | None = None
    expected_lock_version: int | None = Field(default=None, ge=1)

    @field_validator("cron_expression")
    @classmethod
    def check_cron(cls, value: str | None) -> str | None:
        return validate_cron_expression(value) if value is not None else None

    @field_validator("timezone")
    @classmethod
    def check_tz(cls, value: str | None) -> str | None:
        return validate_iana_timezone(value) if value is not None else None


class ScheduleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    workflow_id: uuid.UUID
    workflow_version_id: uuid.UUID
    name: str
    cron_expression: str
    timezone: str
    misfire_policy: MisfirePolicy
    enabled: bool
    next_fire_at: datetime | None
    last_fired_at: datetime | None
    lock_version: int
    created_at: datetime
    updated_at: datetime
