"""Workflow execution request and run inspection service (Phase 05)."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.base import utc_now
from app.db.models import (
    AuditLog,
    IdempotencyKey,
    TaskExecutionLog,
    TaskRun,
    TaskRunState,
    TriggerType,
    Workflow,
    WorkflowRun,
    WorkflowRunState,
    WorkflowVersion,
)
from app.events.publisher import emit_lifecycle_event
from app.schemas.run import RunCreateRequest
from app.services.exceptions import ConflictError, NotFoundError, ValidationDomainError


def _hash_run_request(
    workflow_id: uuid.UUID, version_id: uuid.UUID, payload: dict[str, Any]
) -> str:
    canonical = json.dumps(
        {
            "workflow_id": str(workflow_id),
            "workflow_version_id": str(version_id),
            "trigger_payload": payload,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class RunService:
    """Creates durable pending workflow runs; execution belongs to Phase 06/07."""

    @staticmethod
    async def create_run(
        session: AsyncSession,
        workflow: Workflow,
        payload: RunCreateRequest,
        *,
        idempotency_key: str | None,
        actor_user_id: uuid.UUID,
    ) -> tuple[WorkflowRun, bool]:
        version_id = payload.workflow_version_id or workflow.published_version_id
        if version_id is None:
            raise ValidationDomainError("Workflow must be published before it can be executed")

        version = (
            await session.execute(
                select(WorkflowVersion)
                .options(selectinload(WorkflowVersion.task_definitions))
                .where(
                    WorkflowVersion.id == version_id,
                    WorkflowVersion.workflow_id == workflow.id,
                    WorkflowVersion.workspace_id == workflow.workspace_id,
                    WorkflowVersion.is_published.is_(True),
                )
            )
        ).scalar_one_or_none()
        if version is None:
            raise NotFoundError("Published workflow version not found")

        if idempotency_key:
            req_hash = _hash_run_request(workflow.id, version.id, payload.trigger_payload)
            existing_idem = (
                await session.execute(
                    select(IdempotencyKey).where(
                        IdempotencyKey.workspace_id == workflow.workspace_id,
                        IdempotencyKey.scope == "workflow_run",
                        IdempotencyKey.idempotency_key == idempotency_key,
                    )
                )
            ).scalar_one_or_none()
            if existing_idem is not None:
                if existing_idem.request_hash != req_hash:
                    raise ConflictError(
                        "Idempotency-Key already used with a different request payload"
                    )
                existing_run = (
                    await session.execute(
                        select(WorkflowRun).where(WorkflowRun.id == existing_idem.resource_id)
                    )
                ).scalar_one_or_none()
                if existing_run is not None:
                    return existing_run, True

        run = WorkflowRun(
            workspace_id=workflow.workspace_id,
            workflow_id=workflow.id,
            workflow_version_id=version.id,
            trigger_type=TriggerType.MANUAL,
            idempotency_key=idempotency_key,
            state=WorkflowRunState.PENDING,
            trigger_payload=payload.trigger_payload,
            created_by_user_id=actor_user_id,
        )
        session.add(run)
        try:
            await session.flush()
        except IntegrityError as exc:
            raise ConflictError("Duplicate workflow run request") from exc

        for task_def in version.task_definitions:
            session.add(
                TaskRun(
                    workspace_id=workflow.workspace_id,
                    workflow_run_id=run.id,
                    task_definition_id=task_def.id,
                    node_key=task_def.node_key,
                    execution_key=f"{run.id}:{task_def.node_key}",
                    state=TaskRunState.PENDING,
                    priority=task_def.priority,
                    max_attempts=task_def.max_attempts,
                    timeout_seconds=task_def.timeout_seconds,
                    retry_backoff_seconds=task_def.retry_backoff_seconds,
                    input_payload=dict(task_def.config),
                )
            )

        if idempotency_key:
            session.add(
                IdempotencyKey(
                    workspace_id=workflow.workspace_id,
                    scope="workflow_run",
                    idempotency_key=idempotency_key,
                    request_hash=_hash_run_request(
                        workflow.id, version.id, payload.trigger_payload
                    ),
                    resource_type="workflow_run",
                    resource_id=run.id,
                    response_status=201,
                    expires_at=utc_now() + timedelta(hours=24),
                )
            )

        session.add(
            AuditLog(
                workspace_id=workflow.workspace_id,
                actor_user_id=actor_user_id,
                action="workflow_run_requested",
                resource_type="workflow_run",
                resource_id=run.id,
                details={"workflow_id": str(workflow.id), "version_id": str(version.id)},
            )
        )
        await emit_lifecycle_event(
            session,
            event_type="workflow.started",
            stream_key=f"run:{run.id}",
            workspace_id=workflow.workspace_id,
            workflow_id=workflow.id,
            workflow_run_id=run.id,
            payload={"trigger_type": run.trigger_type.value, "state": run.state.value},
        )
        await session.flush()
        return run, False

    @staticmethod
    async def list_runs(
        session: AsyncSession,
        workspace_id: uuid.UUID,
        workflow_id: uuid.UUID,
        *,
        state: WorkflowRunState | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[WorkflowRun]:
        stmt = select(WorkflowRun).where(
            WorkflowRun.workspace_id == workspace_id,
            WorkflowRun.workflow_id == workflow_id,
        )
        if state is not None:
            stmt = stmt.where(WorkflowRun.state == state)
        stmt = stmt.order_by(WorkflowRun.created_at.desc()).limit(limit).offset(offset)
        return list((await session.execute(stmt)).scalars().all())

    @staticmethod
    async def get_run_by_id(session: AsyncSession, run_id: uuid.UUID) -> WorkflowRun:
        run = (
            await session.execute(
                select(WorkflowRun)
                .options(selectinload(WorkflowRun.task_runs))
                .where(WorkflowRun.id == run_id)
            )
        ).scalar_one_or_none()
        if run is None:
            raise NotFoundError("Workflow run not found")
        return run

    @staticmethod
    async def list_run_tasks(
        session: AsyncSession, run_id: uuid.UUID, *, limit: int = 200, offset: int = 0
    ) -> list[TaskRun]:
        stmt = (
            select(TaskRun)
            .where(TaskRun.workflow_run_id == run_id)
            .order_by(TaskRun.created_at.asc())
            .limit(limit)
            .offset(offset)
        )
        return list((await session.execute(stmt)).scalars().all())

    @staticmethod
    async def list_run_logs(
        session: AsyncSession,
        run_id: uuid.UUID,
        *,
        after_seq: int = 0,
        level: str | None = None,
        search: str | None = None,
        limit: int = 200,
    ) -> list[TaskExecutionLog]:
        stmt = select(TaskExecutionLog).where(
            TaskExecutionLog.workflow_run_id == run_id,
            TaskExecutionLog.sequence > after_seq,
        )
        if level:
            stmt = stmt.where(TaskExecutionLog.level == level.strip().upper())
        if search:
            stmt = stmt.where(TaskExecutionLog.message.ilike(f"%{search.strip()}%"))
        stmt = stmt.order_by(TaskExecutionLog.sequence.asc()).limit(limit)
        return list((await session.execute(stmt)).scalars().all())

    @staticmethod
    async def cancel_run(
        session: AsyncSession, run: WorkflowRun, *, actor_user_id: uuid.UUID
    ) -> WorkflowRun:
        if run.state in {
            WorkflowRunState.SUCCEEDED,
            WorkflowRunState.FAILED,
            WorkflowRunState.CANCELLED,
        }:
            raise ConflictError(f"Cannot cancel workflow run in terminal state {run.state.value}")

        now = utc_now()
        run.cancel_requested_at = now
        if run.state == WorkflowRunState.PENDING:
            run.state = WorkflowRunState.CANCELLED
            run.finished_at = now
            for task_run in run.task_runs:
                if task_run.state == TaskRunState.PENDING:
                    task_run.state = TaskRunState.CANCELLED
                    task_run.finished_at = now
            await emit_lifecycle_event(
                session,
                event_type="workflow.cancelled",
                stream_key=f"run:{run.id}",
                workspace_id=run.workspace_id,
                workflow_id=run.workflow_id,
                workflow_run_id=run.id,
                payload={"state": run.state.value},
            )

        session.add(
            AuditLog(
                workspace_id=run.workspace_id,
                actor_user_id=actor_user_id,
                action="workflow_run_cancel_requested",
                resource_type="workflow_run",
                resource_id=run.id,
                details={"state": run.state.value},
            )
        )
        await session.flush()
        return run
