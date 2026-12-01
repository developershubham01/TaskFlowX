"""Cron schedule management service (execution belongs to Phase 06)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from croniter import croniter
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AuditLog, Workflow, WorkflowSchedule, WorkflowVersion
from app.schemas.run import ScheduleCreateRequest, ScheduleUpdateRequest
from app.services.exceptions import ConflictError, NotFoundError, ValidationDomainError


def compute_next_fire_at(cron_expression: str, timezone_name: str) -> datetime:
    """Compute the next UTC occurrence for a cron expression in an IANA timezone."""
    tz = ZoneInfo(timezone_name)
    local_now = datetime.now(tz)
    next_local = croniter(cron_expression, local_now).get_next(datetime)
    if next_local.tzinfo is None:
        next_local = next_local.replace(tzinfo=tz)
    return next_local.astimezone(UTC)


class ScheduleService:
    """Manages workflow cron schedules with timezone and optimistic concurrency checks."""

    @staticmethod
    async def create_schedule(
        session: AsyncSession,
        workflow: Workflow,
        payload: ScheduleCreateRequest,
        *,
        actor_user_id: uuid.UUID,
    ) -> WorkflowSchedule:
        version_id = payload.workflow_version_id or workflow.published_version_id
        if version_id is None:
            raise ValidationDomainError("Workflow must be published before scheduling")

        version = (
            await session.execute(
                select(WorkflowVersion).where(
                    WorkflowVersion.id == version_id,
                    WorkflowVersion.workflow_id == workflow.id,
                    WorkflowVersion.workspace_id == workflow.workspace_id,
                    WorkflowVersion.is_published.is_(True),
                )
            )
        ).scalar_one_or_none()
        if version is None:
            raise NotFoundError("Published workflow version not found")

        next_fire = (
            compute_next_fire_at(payload.cron_expression, payload.timezone)
            if payload.enabled
            else None
        )
        schedule = WorkflowSchedule(
            workspace_id=workflow.workspace_id,
            workflow_id=workflow.id,
            workflow_version_id=version.id,
            name=payload.name,
            cron_expression=payload.cron_expression,
            timezone=payload.timezone,
            misfire_policy=payload.misfire_policy,
            enabled=payload.enabled,
            next_fire_at=next_fire,
        )
        session.add(schedule)
        try:
            await session.flush()
        except IntegrityError as exc:
            raise ConflictError(f"Schedule '{payload.name}' already exists in workspace") from exc

        session.add(
            AuditLog(
                workspace_id=workflow.workspace_id,
                actor_user_id=actor_user_id,
                action="schedule_created",
                resource_type="workflow_schedule",
                resource_id=schedule.id,
                details={
                    "cron_expression": schedule.cron_expression,
                    "timezone": schedule.timezone,
                },
            )
        )
        await session.flush()
        return schedule

    @staticmethod
    async def list_schedules(
        session: AsyncSession,
        workspace_id: uuid.UUID,
        workflow_id: uuid.UUID,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[WorkflowSchedule]:
        stmt = (
            select(WorkflowSchedule)
            .where(
                WorkflowSchedule.workspace_id == workspace_id,
                WorkflowSchedule.workflow_id == workflow_id,
            )
            .order_by(WorkflowSchedule.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list((await session.execute(stmt)).scalars().all())

    @staticmethod
    async def get_schedule_by_id(session: AsyncSession, schedule_id: uuid.UUID) -> WorkflowSchedule:
        schedule = (
            await session.execute(
                select(WorkflowSchedule).where(WorkflowSchedule.id == schedule_id)
            )
        ).scalar_one_or_none()
        if schedule is None:
            raise NotFoundError("Schedule not found")
        return schedule

    @staticmethod
    async def update_schedule(
        session: AsyncSession,
        schedule: WorkflowSchedule,
        payload: ScheduleUpdateRequest,
        *,
        actor_user_id: uuid.UUID,
    ) -> WorkflowSchedule:
        if (
            payload.expected_lock_version is not None
            and schedule.lock_version != payload.expected_lock_version
        ):
            raise ConflictError("Schedule was modified concurrently")

        if payload.name is not None:
            schedule.name = payload.name
        if payload.cron_expression is not None:
            schedule.cron_expression = payload.cron_expression
        if payload.timezone is not None:
            schedule.timezone = payload.timezone
        if payload.misfire_policy is not None:
            schedule.misfire_policy = payload.misfire_policy
        if payload.enabled is not None:
            schedule.enabled = payload.enabled

        schedule.next_fire_at = (
            compute_next_fire_at(schedule.cron_expression, schedule.timezone)
            if schedule.enabled
            else None
        )
        try:
            await session.flush()
        except IntegrityError as exc:
            raise ConflictError("Schedule name already exists in workspace") from exc

        session.add(
            AuditLog(
                workspace_id=schedule.workspace_id,
                actor_user_id=actor_user_id,
                action="schedule_updated",
                resource_type="workflow_schedule",
                resource_id=schedule.id,
                details={"enabled": schedule.enabled},
            )
        )
        await session.flush()
        return schedule

    @staticmethod
    async def set_enabled(
        session: AsyncSession,
        schedule: WorkflowSchedule,
        *,
        enabled: bool,
        actor_user_id: uuid.UUID,
    ) -> WorkflowSchedule:
        schedule.enabled = enabled
        schedule.next_fire_at = (
            compute_next_fire_at(schedule.cron_expression, schedule.timezone) if enabled else None
        )
        session.add(
            AuditLog(
                workspace_id=schedule.workspace_id,
                actor_user_id=actor_user_id,
                action="schedule_resumed" if enabled else "schedule_paused",
                resource_type="workflow_schedule",
                resource_id=schedule.id,
                details={},
            )
        )
        await session.flush()
        return schedule

    @staticmethod
    async def delete_schedule(
        session: AsyncSession, schedule: WorkflowSchedule, *, actor_user_id: uuid.UUID
    ) -> None:
        workspace_id = schedule.workspace_id
        schedule_id = schedule.id
        await session.delete(schedule)
        session.add(
            AuditLog(
                workspace_id=workspace_id,
                actor_user_id=actor_user_id,
                action="schedule_deleted",
                resource_type="workflow_schedule",
                resource_id=schedule_id,
                details={},
            )
        )
        await session.flush()
