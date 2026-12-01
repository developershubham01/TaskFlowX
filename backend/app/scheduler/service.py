"""Distributed PostgreSQL-backed DAG & Cron Scheduler Service (Phase 06)."""

from __future__ import annotations

import logging
import socket
import uuid
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from time import perf_counter
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.base import utc_now
from app.db.models import (
    OutboxEvent,
    OutboxStatus,
    SchedulerInstance,
    TaskAttempt,
    TaskAttemptOutcome,
    TaskDefinition,
    TaskExecutionLog,
    TaskPriority,
    TaskRun,
    TaskRunState,
    TriggerType,
    WorkerInstance,
    WorkerStatus,
    WorkflowRun,
    WorkflowRunState,
    WorkflowSchedule,
    WorkflowVersion,
)
from app.db.session import DatabaseManager
from app.events.publisher import emit_lifecycle_event
from app.scheduler.cron import CronScheduler
from app.scheduler.dag import DagGraph
from app.scheduler.retry import compute_next_retry_at, is_retry_eligible
from app.scheduler.state_machine import (
    compute_aggregated_workflow_state,
    transition_task_state,
    transition_workflow_state,
)

logger = logging.getLogger("taskflowx.scheduler")

PRIORITY_RANK: dict[TaskPriority, int] = {
    TaskPriority.CRITICAL: 0,
    TaskPriority.HIGH: 1,
    TaskPriority.NORMAL: 2,
    TaskPriority.LOW: 3,
}


@dataclass
class SchedulerMetrics:
    """Low-cardinality in-process scheduler metrics."""

    iterations_total: int = 0
    tasks_eligible_total: int = 0
    outbox_events_created_total: int = 0
    cron_triggers_total: int = 0
    retries_scheduled_total: int = 0
    runs_completed_total: int = 0
    errors_total: int = 0
    last_iteration_duration_ms: float = 0.0

    def to_dict(self) -> dict[str, int | float]:
        return {
            "iterations_total": self.iterations_total,
            "tasks_eligible_total": self.tasks_eligible_total,
            "outbox_events_created_total": self.outbox_events_created_total,
            "cron_triggers_total": self.cron_triggers_total,
            "retries_scheduled_total": self.retries_scheduled_total,
            "runs_completed_total": self.runs_completed_total,
            "errors_total": self.errors_total,
            "last_iteration_duration_ms": self.last_iteration_duration_ms,
        }

    def to_prometheus_text(self, instance_id: str) -> str:
        lbl = f'instance="{instance_id}"'
        lines = [
            "# HELP taskflowx_scheduler_iterations_total Total scheduling loop iterations",
            "# TYPE taskflowx_scheduler_iterations_total counter",
            f"taskflowx_scheduler_iterations_total{{{lbl}}} {self.iterations_total}",
            "# HELP taskflowx_scheduler_outbox_events_total Total outbox dispatch events created",
            "# TYPE taskflowx_scheduler_outbox_events_total counter",
            f"taskflowx_scheduler_outbox_events_total{{{lbl}}} {self.outbox_events_created_total}",
            "# HELP taskflowx_scheduler_cron_triggers_total Total cron workflow runs created",
            "# TYPE taskflowx_scheduler_cron_triggers_total counter",
            f"taskflowx_scheduler_cron_triggers_total{{{lbl}}} {self.cron_triggers_total}",
            "# HELP taskflowx_scheduler_retries_total Total retry tasks re-queued",
            "# TYPE taskflowx_scheduler_retries_total counter",
            f"taskflowx_scheduler_retries_total{{{lbl}}} {self.retries_scheduled_total}",
            "# HELP taskflowx_scheduler_errors_total Total scheduler iteration errors",
            "# TYPE taskflowx_scheduler_errors_total counter",
            f"taskflowx_scheduler_errors_total{{{lbl}}} {self.errors_total}",
            "# HELP taskflowx_scheduler_iteration_duration_ms Last iteration duration (ms)",
            "# TYPE taskflowx_scheduler_iteration_duration_ms gauge",
            f"taskflowx_scheduler_iteration_duration_ms{{{lbl}}} {self.last_iteration_duration_ms}",
        ]
        return "\n".join(lines) + "\n"


@dataclass
class TickSummary:
    cron_runs_created: int = 0
    tasks_dispatched: int = 0
    retries_dispatched: int = 0
    tasks_skipped: int = 0
    runs_completed: int = 0


def effective_priority_key(
    task_run: TaskRun, now_utc: datetime, aging_seconds: int
) -> tuple[int, datetime]:
    """Compute aging-adjusted priority rank + FIFO created_at tiebreaker."""
    base_rank = PRIORITY_RANK.get(task_run.priority, 2)
    age_seconds = max(0.0, (now_utc - task_run.created_at).total_seconds())
    boost = int(age_seconds // aging_seconds) if aging_seconds > 0 else 0
    return max(0, base_rank - boost), task_run.created_at


class SchedulerService:
    """Coordinates cron triggers, DAG dependency evaluation, retries, and outbox creation."""

    def __init__(
        self,
        settings: Settings,
        *,
        instance_id: str | None = None,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self.settings = settings
        self.instance_id = (
            instance_id
            or settings.scheduler_instance_id
            or f"scheduler-{socket.gethostname()}-{uuid.uuid4().hex[:6]}"
        )
        self.clock = clock
        self.cron = CronScheduler(clock=clock, max_catch_up=settings.scheduler_max_catch_up)
        self.metrics = SchedulerMetrics()

    async def run_tick(self, db: DatabaseManager) -> TickSummary:
        """Execute one bounded scheduling cycle across cron, DAG runs, and heartbeat."""
        started = perf_counter()
        summary = TickSummary()
        try:
            async with db.transaction() as session:
                await self._recover_expired_leases(session)
            async with db.transaction() as session:
                summary.cron_runs_created = await self._process_due_schedules(session)
            async with db.transaction() as session:
                await self._process_active_runs(session, summary)

            self.metrics.iterations_total += 1
            self.metrics.cron_triggers_total += summary.cron_runs_created
            self.metrics.outbox_events_created_total += (
                summary.tasks_dispatched + summary.retries_dispatched
            )
            self.metrics.retries_scheduled_total += summary.retries_dispatched
            self.metrics.runs_completed_total += summary.runs_completed
            self.metrics.last_iteration_duration_ms = round((perf_counter() - started) * 1000.0, 2)

            async with db.transaction() as session:
                await self._record_heartbeat(session, WorkerStatus.ONLINE)
            return summary
        except Exception:
            self.metrics.errors_total += 1
            logger.exception("scheduler_tick_failed")
            raise

    async def _process_due_schedules(self, session: AsyncSession) -> int:
        now_utc = self.clock()
        stmt = (
            select(WorkflowSchedule)
            .where(
                WorkflowSchedule.enabled.is_(True),
                WorkflowSchedule.next_fire_at.is_not(None),
                WorkflowSchedule.next_fire_at <= now_utc,
            )
            .order_by(WorkflowSchedule.next_fire_at.asc())
            .limit(self.settings.scheduler_batch_size)
            .with_for_update(skip_locked=True)
        )
        schedules = list((await session.execute(stmt)).scalars().all())
        created_count = 0

        for schedule in schedules:
            occurrences, next_fire = self.cron.evaluate_due_occurrences(schedule)
            if occurrences:
                version = (
                    await session.execute(
                        select(WorkflowVersion).where(
                            WorkflowVersion.id == schedule.workflow_version_id
                        )
                    )
                ).scalar_one_or_none()
                task_defs = (
                    list(
                        (
                            await session.execute(
                                select(TaskDefinition).where(
                                    TaskDefinition.workflow_version_id
                                    == schedule.workflow_version_id
                                )
                            )
                        )
                        .scalars()
                        .all()
                    )
                    if version is not None
                    else []
                )
                for occ in occurrences:
                    insert_stmt = (
                        pg_insert(WorkflowRun)
                        .values(
                            id=uuid.uuid4(),
                            workspace_id=schedule.workspace_id,
                            workflow_id=schedule.workflow_id,
                            workflow_version_id=schedule.workflow_version_id,
                            schedule_id=schedule.id,
                            scheduled_for=occ,
                            trigger_type=TriggerType.SCHEDULE,
                            state=WorkflowRunState.PENDING,
                            last_event_seq=0,
                            trigger_payload={"scheduled_for": occ.isoformat()},
                            lock_version=1,
                            created_at=now_utc,
                            updated_at=now_utc,
                        )
                        .on_conflict_do_nothing(
                            index_elements=["schedule_id", "scheduled_for"],
                            index_where=WorkflowRun.schedule_id.is_not(None)
                            & WorkflowRun.scheduled_for.is_not(None),
                        )
                        .returning(WorkflowRun.id)
                    )
                    inserted_id = (await session.execute(insert_stmt)).scalar_one_or_none()
                    if inserted_id is not None:
                        for task_def in task_defs:
                            session.add(
                                TaskRun(
                                    workspace_id=schedule.workspace_id,
                                    workflow_run_id=inserted_id,
                                    task_definition_id=task_def.id,
                                    node_key=task_def.node_key,
                                    execution_key=f"{inserted_id}:{task_def.node_key}",
                                    state=TaskRunState.PENDING,
                                    priority=task_def.priority,
                                    max_attempts=task_def.max_attempts,
                                    timeout_seconds=task_def.timeout_seconds,
                                    retry_backoff_seconds=task_def.retry_backoff_seconds,
                                    input_payload=dict(task_def.config),
                                )
                            )
                        created_count += 1
                        schedule.last_fired_at = occ
                        logger.info("scheduler_cron_triggered")

            schedule.next_fire_at = next_fire

        await session.flush()
        return created_count

    async def _recover_expired_leases(self, session: AsyncSession) -> int:
        """Recover RUNNING tasks whose worker lease expired and mark stale workers OFFLINE."""
        now_utc = self.clock()
        stale_cutoff = now_utc - timedelta(seconds=self.settings.worker_heartbeat_timeout_seconds)
        await session.execute(
            update(WorkerInstance)
            .where(
                WorkerInstance.status != WorkerStatus.OFFLINE,
                WorkerInstance.last_heartbeat_at <= stale_cutoff,
            )
            .values(status=WorkerStatus.OFFLINE, active_tasks=0, updated_at=now_utc)
        )

        stmt = (
            select(TaskRun)
            .where(
                TaskRun.state == TaskRunState.RUNNING,
                TaskRun.lease_expires_at.is_not(None),
                TaskRun.lease_expires_at <= now_utc,
            )
            .order_by(TaskRun.lease_expires_at.asc())
            .limit(self.settings.scheduler_batch_size)
            .with_for_update(skip_locked=True)
        )
        expired_tasks = list((await session.execute(stmt)).scalars().all())
        recovered = 0
        for tr in expired_tasks:
            fence = tr.current_lease_token
            if fence is not None:
                await session.execute(
                    update(TaskAttempt)
                    .where(
                        TaskAttempt.task_run_id == tr.id,
                        TaskAttempt.fence_token == fence,
                        TaskAttempt.outcome == TaskAttemptOutcome.RUNNING,
                    )
                    .values(
                        outcome=TaskAttemptOutcome.TIMED_OUT,
                        finished_at=now_utc,
                        error_message="Worker lease expired; recovered by scheduler",
                    )
                )

            tr.current_lease_token = None
            tr.lease_expires_at = None
            tr.claimed_by_worker_id = None
            tr.error_summary = "Worker lease expired"

            if is_retry_eligible(tr):
                transition_task_state(tr, TaskRunState.RETRY_WAIT, now=now_utc)
                tr.next_retry_at = compute_next_retry_at(tr, now=now_utc)
            else:
                transition_task_state(tr, TaskRunState.FAILED, now=now_utc)

            recovered += 1
            logger.warning("scheduler_lease_recovered")

        await session.flush()
        return recovered

    async def _process_active_runs(self, session: AsyncSession, summary: TickSummary) -> None:
        now_utc = self.clock()
        active_states = [TaskRunState.QUEUED, TaskRunState.RUNNING]

        # Snapshot current concurrency usage
        active_rows = (
            await session.execute(
                select(
                    TaskRun.workspace_id,
                    WorkflowRun.workflow_id,
                    func.count(TaskRun.id),
                )
                .join(WorkflowRun, WorkflowRun.id == TaskRun.workflow_run_id)
                .where(TaskRun.state.in_(active_states))
                .group_by(TaskRun.workspace_id, WorkflowRun.workflow_id)
            )
        ).all()

        global_active = sum(int(cnt) for _, _, cnt in active_rows)
        ws_active: Counter[uuid.UUID] = Counter()
        wf_active: Counter[uuid.UUID] = Counter()
        for ws_id, wf_id, cnt in active_rows:
            ws_active[ws_id] += int(cnt)
            wf_active[wf_id] += int(cnt)

        runs_stmt = (
            select(WorkflowRun)
            .where(WorkflowRun.state.in_([WorkflowRunState.PENDING, WorkflowRunState.RUNNING]))
            .order_by(WorkflowRun.created_at.asc())
            .limit(self.settings.scheduler_batch_size)
            .with_for_update(skip_locked=True)
        )
        runs = list((await session.execute(runs_stmt)).scalars().all())
        if not runs:
            return

        dispatched_in_tick = 0
        for run in runs:
            version = (
                await session.execute(
                    select(WorkflowVersion).where(WorkflowVersion.id == run.workflow_version_id)
                )
            ).scalar_one()
            task_defs = {
                td.id: td
                for td in (
                    await session.execute(
                        select(TaskDefinition).where(
                            TaskDefinition.workflow_version_id == version.id
                        )
                    )
                )
                .scalars()
                .all()
            }
            task_runs = list(
                (
                    await session.execute(
                        select(TaskRun)
                        .where(TaskRun.workflow_run_id == run.id)
                        .order_by(TaskRun.created_at.asc())
                        .with_for_update()
                    )
                )
                .scalars()
                .all()
            )

            if run.cancel_requested_at is not None:
                for tr in task_runs:
                    if tr.state in {TaskRunState.PENDING, TaskRunState.RETRY_WAIT}:
                        transition_task_state(tr, TaskRunState.CANCELLED, now=now_utc)
                await self._reconcile_run(session, run, task_runs, now_utc, summary)
                continue

            dag = DagGraph.from_dict(version.dag_definition)
            pending_keys = {tr.node_key for tr in task_runs if tr.state == TaskRunState.PENDING}
            succeeded_keys = {tr.node_key for tr in task_runs if tr.state == TaskRunState.SUCCEEDED}
            failed_or_skipped_keys = {
                tr.node_key
                for tr in task_runs
                if tr.state in {TaskRunState.FAILED, TaskRunState.SKIPPED, TaskRunState.CANCELLED}
            }
            by_key = {tr.node_key: tr for tr in task_runs}

            # Propagate dependency failures -> SKIPPED
            for skip_key in dag.unresolvable_tasks(pending_keys, failed_or_skipped_keys):
                tr = by_key[skip_key]
                transition_task_state(tr, TaskRunState.SKIPPED, now=now_utc)
                pending_keys.discard(skip_key)
                summary.tasks_skipped += 1
                await self._append_log(
                    session,
                    run,
                    tr,
                    event_type="task_skipped",
                    message="Skipped due to upstream failure or cancellation",
                    now_utc=now_utc,
                )

            # Collect eligible PENDING (DAG parents all succeeded) and due RETRY_WAIT tasks
            eligible_pending_keys = set(dag.eligible_tasks(pending_keys, succeeded_keys))
            candidates: list[TaskRun] = [by_key[k] for k in eligible_pending_keys]
            for tr in task_runs:
                if (
                    tr.state == TaskRunState.RETRY_WAIT
                    and is_retry_eligible(tr)
                    and (tr.next_retry_at is None or tr.next_retry_at <= now_utc)
                ):
                    candidates.append(tr)

            self.metrics.tasks_eligible_total += len(candidates)
            candidates.sort(
                key=lambda item: effective_priority_key(
                    item, now_utc, self.settings.scheduler_aging_seconds
                )
            )

            for tr in candidates:
                if dispatched_in_tick >= self.settings.scheduler_batch_size:
                    break
                if global_active >= self.settings.scheduler_global_concurrency:
                    break
                if ws_active[run.workspace_id] >= self.settings.scheduler_workspace_concurrency:
                    break
                if wf_active[run.workflow_id] >= self.settings.scheduler_workflow_concurrency:
                    break

                was_retry = tr.state == TaskRunState.RETRY_WAIT
                transition_task_state(tr, TaskRunState.QUEUED, now=now_utc)
                tr.next_retry_at = None
                dispatch_attempt = tr.attempt_count + 1
                task_def = task_defs[tr.task_definition_id]
                await self._insert_outbox_event(
                    session=session,
                    run=run,
                    task_run=tr,
                    task_def=task_def,
                    dispatch_attempt=dispatch_attempt,
                    now_utc=now_utc,
                )
                await self._append_log(
                    session,
                    run,
                    tr,
                    event_type="task_retry_queued" if was_retry else "task_queued",
                    message=f"Queued attempt {dispatch_attempt} for dispatch",
                    now_utc=now_utc,
                )

                global_active += 1
                ws_active[run.workspace_id] += 1
                wf_active[run.workflow_id] += 1
                dispatched_in_tick += 1
                if was_retry:
                    summary.retries_dispatched += 1
                    logger.info("scheduler_retry_queued")
                else:
                    summary.tasks_dispatched += 1
                    logger.info("scheduler_task_dispatched")

            await self._reconcile_run(session, run, task_runs, now_utc, summary)

        await session.flush()

    async def _reconcile_run(
        self,
        session: AsyncSession,
        run: WorkflowRun,
        task_runs: list[TaskRun],
        now_utc: datetime,
        summary: TickSummary,
    ) -> None:
        target = compute_aggregated_workflow_state(run, task_runs)
        if target != run.state:
            transition_workflow_state(run, target, now=now_utc)
            if target in {
                WorkflowRunState.SUCCEEDED,
                WorkflowRunState.FAILED,
                WorkflowRunState.CANCELLED,
            }:
                summary.runs_completed += 1
                logger.info("scheduler_run_completed")
                ev_map = {
                    WorkflowRunState.SUCCEEDED: "workflow.completed",
                    WorkflowRunState.FAILED: "workflow.failed",
                    WorkflowRunState.CANCELLED: "workflow.cancelled",
                }
                await emit_lifecycle_event(
                    session,
                    event_type=ev_map[target],  # type: ignore[arg-type]
                    stream_key=f"run:{run.id}",
                    workspace_id=run.workspace_id,
                    workflow_id=run.workflow_id,
                    workflow_run_id=run.id,
                    payload={"state": target.value},
                    created_at=now_utc,
                )
            run.last_event_seq += 1
            session.add(
                TaskExecutionLog(
                    workspace_id=run.workspace_id,
                    workflow_run_id=run.id,
                    sequence=run.last_event_seq,
                    event_type=f"workflow_{target.value.lower()}",
                    level="INFO",
                    message=f"Workflow run transitioned to {target.value}",
                    payload={"state": target.value},
                    created_at=now_utc,
                )
            )

    async def _insert_outbox_event(
        self,
        *,
        session: AsyncSession,
        run: WorkflowRun,
        task_run: TaskRun,
        task_def: TaskDefinition,
        dispatch_attempt: int,
        now_utc: datetime,
    ) -> None:
        event_id = uuid.uuid4()
        idem_key = f"task_dispatch:{task_run.id}:{dispatch_attempt}"
        payload: dict[str, Any] = {
            "event_id": str(event_id),
            "event_type": "task.dispatch",
            "schema_version": "1.0",
            "workspace_id": str(run.workspace_id),
            "workflow_run_id": str(run.id),
            "task_run_id": str(task_run.id),
            "workflow_version_id": str(run.workflow_version_id),
            "node_key": task_run.node_key,
            "task_type": task_def.task_type,
            "config": task_run.input_payload,
            "priority": task_run.priority.value,
            "dispatch_attempt": dispatch_attempt,
            "created_at": now_utc.isoformat(),
        }
        stmt = (
            pg_insert(OutboxEvent)
            .values(
                id=event_id,
                workspace_id=run.workspace_id,
                aggregate_type="task_run",
                aggregate_id=task_run.id,
                topic=f"tasks.{task_run.priority.value.lower()}",
                idempotency_key=idem_key,
                payload=payload,
                status=OutboxStatus.PENDING,
                available_at=now_utc,
                attempts=0,
                created_at=now_utc,
            )
            .on_conflict_do_nothing(
                index_elements=["idempotency_key"],
                index_where=OutboxEvent.idempotency_key.is_not(None),
            )
        )
        await session.execute(stmt)

    async def _append_log(
        self,
        session: AsyncSession,
        run: WorkflowRun,
        task_run: TaskRun,
        *,
        event_type: str,
        message: str,
        now_utc: datetime,
    ) -> None:
        run.last_event_seq += 1
        session.add(
            TaskExecutionLog(
                workspace_id=run.workspace_id,
                workflow_run_id=run.id,
                task_run_id=task_run.id,
                sequence=run.last_event_seq,
                event_type=event_type,
                level="INFO",
                message=message,
                payload={"node_key": task_run.node_key, "state": task_run.state.value},
                created_at=now_utc,
            )
        )
        lifecycle_type = "task.skipped" if event_type == "task_skipped" else "task.queued"
        await emit_lifecycle_event(
            session,
            event_type=lifecycle_type,  # type: ignore[arg-type]
            stream_key=f"run:{run.id}",
            workspace_id=run.workspace_id,
            workflow_id=run.workflow_id,
            workflow_run_id=run.id,
            task_run_id=task_run.id,
            payload={"node_key": task_run.node_key, "state": task_run.state.value},
            created_at=now_utc,
        )

    async def _record_heartbeat(self, session: AsyncSession, status_val: WorkerStatus) -> None:
        now_utc = self.clock()
        stmt = (
            pg_insert(SchedulerInstance)
            .values(
                id=uuid.uuid4(),
                instance_id=self.instance_id,
                hostname=socket.gethostname(),
                status=status_val,
                metrics_snapshot=self.metrics.to_dict(),
                last_heartbeat_at=now_utc,
                started_at=now_utc,
                updated_at=now_utc,
            )
            .on_conflict_do_update(
                index_elements=["instance_id"],
                set_={
                    "status": status_val,
                    "metrics_snapshot": self.metrics.to_dict(),
                    "last_heartbeat_at": now_utc,
                    "updated_at": now_utc,
                },
            )
        )
        await session.execute(stmt)

    async def mark_offline(self, db: DatabaseManager) -> None:
        async with db.transaction() as session:
            await self._record_heartbeat(session, WorkerStatus.OFFLINE)
