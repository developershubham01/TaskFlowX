"""Distributed Worker Engine with atomic claim, attempt fencing, lease renewal, and DLQ."""

from __future__ import annotations

import asyncio
import json
import logging
import socket
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from time import perf_counter
from typing import Any

from aio_pika.abc import AbstractIncomingMessage
from pydantic import ValidationError
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.core.config import Settings
from app.core.redaction import redact_text
from app.db.base import utc_now
from app.db.models import (
    DeadLetterEvent,
    TaskAttempt,
    TaskAttemptOutcome,
    TaskDefinition,
    TaskDependency,
    TaskExecutionLog,
    TaskRun,
    TaskRunState,
    WorkerInstance,
    WorkerStatus,
    WorkflowRun,
)
from app.db.session import DatabaseManager
from app.events.publisher import emit_lifecycle_event
from app.messaging.broker import RabbitMQBroker
from app.messaging.dispatcher import OutboxDispatchMessage
from app.messaging.topology import weighted_queue_cycle
from app.scheduler.retry import compute_next_retry_at, is_retry_eligible
from app.scheduler.state_machine import transition_task_state
from app.worker.executor import TaskExecutor
from app.worker.registry import (
    NonRetryableTaskError,
    TaskContext,
    TaskRegistry,
    UnknownTaskTypeError,
    get_task_registry,
)

logger = logging.getLogger("taskflowx.worker")
WORKER_VERSION = "0.2.0"


@dataclass
class WorkerMetrics:
    tasks_completed_total: int = 0
    tasks_failed_total: int = 0
    tasks_retried_total: int = 0
    tasks_cancelled_total: int = 0
    duplicates_ignored_total: int = 0
    stale_fenced_total: int = 0
    dead_lettered_total: int = 0
    active_tasks: int = 0

    def to_dict(self) -> dict[str, int]:
        return {
            "tasks_completed_total": self.tasks_completed_total,
            "tasks_failed_total": self.tasks_failed_total,
            "tasks_retried_total": self.tasks_retried_total,
            "tasks_cancelled_total": self.tasks_cancelled_total,
            "duplicates_ignored_total": self.duplicates_ignored_total,
            "stale_fenced_total": self.stale_fenced_total,
            "dead_lettered_total": self.dead_lettered_total,
            "active_tasks": self.active_tasks,
        }

    def to_prometheus_text(self, worker_key: str) -> str:
        lbl = f'worker="{worker_key}"'
        return (
            "# HELP taskflowx_worker_tasks_completed_total Succeeded tasks\n"
            "# TYPE taskflowx_worker_tasks_completed_total counter\n"
            f"taskflowx_worker_tasks_completed_total{{{lbl}}} {self.tasks_completed_total}\n"
            "# HELP taskflowx_worker_tasks_failed_total Permanently failed tasks\n"
            "# TYPE taskflowx_worker_tasks_failed_total counter\n"
            f"taskflowx_worker_tasks_failed_total{{{lbl}}} {self.tasks_failed_total}\n"
            "# HELP taskflowx_worker_tasks_retried_total Retried tasks\n"
            "# TYPE taskflowx_worker_tasks_retried_total counter\n"
            f"taskflowx_worker_tasks_retried_total{{{lbl}}} {self.tasks_retried_total}\n"
            "# HELP taskflowx_worker_duplicates_ignored_total Duplicate deliveries ignored\n"
            "# TYPE taskflowx_worker_duplicates_ignored_total counter\n"
            f"taskflowx_worker_duplicates_ignored_total{{{lbl}}} {self.duplicates_ignored_total}\n"
            "# HELP taskflowx_worker_stale_fenced_total Stale attempts fenced\n"
            "# TYPE taskflowx_worker_stale_fenced_total counter\n"
            f"taskflowx_worker_stale_fenced_total{{{lbl}}} {self.stale_fenced_total}\n"
            "# HELP taskflowx_worker_active_tasks Currently running tasks\n"
            "# TYPE taskflowx_worker_active_tasks gauge\n"
            f"taskflowx_worker_active_tasks{{{lbl}}} {self.active_tasks}\n"
        )


class WorkerService:
    """Consumes RabbitMQ task messages, claims fenced attempts, and executes tasks."""

    def __init__(
        self,
        settings: Settings,
        *,
        worker_key: str | None = None,
        registry: TaskRegistry | None = None,
        executor: TaskExecutor | None = None,
        queue_prefix: str = "taskflowx",
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self.settings = settings
        self.worker_key = (
            worker_key
            or settings.worker_instance_id
            or f"worker-{socket.gethostname()}-{uuid.uuid4().hex[:6]}"
        )
        self.worker_db_id: uuid.UUID | None = None
        self.registry = registry or get_task_registry()
        self.executor = executor or TaskExecutor(
            max_threads=settings.worker_concurrency,
            max_processes=settings.worker_process_pool_size,
        )
        self.clock = clock
        self.metrics = WorkerMetrics()
        self.draining = False
        self._queue_cycle = weighted_queue_cycle(prefix=queue_prefix)
        self._cycle_idx = 0

    async def register_or_heartbeat(
        self, db: DatabaseManager, *, status_override: WorkerStatus | None = None
    ) -> uuid.UUID:
        now_utc = self.clock()
        if status_override is not None:
            status_val = status_override
        elif self.draining:
            status_val = WorkerStatus.DRAINING
        elif self.metrics.active_tasks >= self.settings.worker_concurrency:
            status_val = WorkerStatus.BUSY
        else:
            status_val = WorkerStatus.ONLINE

        capabilities = {
            "queues": ["CRITICAL", "HIGH", "NORMAL", "LOW"],
            "tasks": self.registry.list_types(),
        }
        async with db.transaction() as session:
            stmt = (
                pg_insert(WorkerInstance)
                .values(
                    id=uuid.uuid4(),
                    worker_key=self.worker_key,
                    hostname=socket.gethostname(),
                    worker_version=WORKER_VERSION,
                    capabilities=capabilities,
                    max_concurrency=self.settings.worker_concurrency,
                    active_tasks=self.metrics.active_tasks,
                    status=status_val,
                    last_heartbeat_at=now_utc,
                    started_at=now_utc,
                    updated_at=now_utc,
                )
                .on_conflict_do_update(
                    index_elements=["worker_key"],
                    set_={
                        "worker_version": WORKER_VERSION,
                        "capabilities": capabilities,
                        "max_concurrency": self.settings.worker_concurrency,
                        "active_tasks": self.metrics.active_tasks,
                        "status": status_val,
                        "last_heartbeat_at": now_utc,
                        "updated_at": now_utc,
                    },
                )
                .returning(WorkerInstance.id)
            )
            self.worker_db_id = (await session.execute(stmt)).scalar_one()
        return self.worker_db_id

    async def poll_one_message(self, broker: RabbitMQBroker) -> AbstractIncomingMessage | None:
        """Poll queues using weighted 4:3:2:1 cycle with immediate fallback."""
        total = len(self._queue_cycle)
        for offset in range(total):
            idx = (self._cycle_idx + offset) % total
            queue_name = self._queue_cycle[idx]
            msg = await broker.get_message(queue_name)
            if msg is not None:
                self._cycle_idx = (idx + 1) % total
                return msg
        self._cycle_idx = (self._cycle_idx + 1) % total
        return None

    async def process_incoming(
        self,
        db: DatabaseManager,
        broker: RabbitMQBroker,
        incoming: AbstractIncomingMessage,
    ) -> None:
        """Process a single RabbitMQ message end-to-end with fencing and DB-first ACK."""
        try:
            raw_obj = json.loads(incoming.body.decode("utf-8"))
            msg = OutboxDispatchMessage.model_validate(raw_obj)
        except (UnicodeDecodeError, json.JSONDecodeError, ValidationError) as exc:
            await self._handle_dead_letter(
                db,
                broker,
                incoming=incoming,
                reason=f"Malformed task message: {type(exc).__name__}",
                event_id=None,
                task_run_id=None,
            )
            await incoming.ack()
            return

        if self.worker_db_id is None:
            await self.register_or_heartbeat(db)
        assert self.worker_db_id is not None

        # 1. Atomic claim & fencing token assignment in short PostgreSQL TX
        now_utc = self.clock()
        fence_token = uuid.uuid4()
        lease_expires_at = now_utc + timedelta(seconds=self.settings.worker_lease_duration_seconds)
        claimed_ctx: TaskContext | None = None
        claimed_attempt_id: uuid.UUID | None = None
        timeout_seconds = 60

        async with db.transaction() as session:
            tr = (
                await session.execute(
                    select(TaskRun).where(TaskRun.id == msg.task_run_id).with_for_update()
                )
            ).scalar_one_or_none()
            if tr is None:
                await self._record_dlq_row(
                    session,
                    event_id=msg.event_id,
                    task_run_id=msg.task_run_id,
                    routing_key=incoming.routing_key or f"tasks.{msg.priority.value.lower()}",
                    reason="TaskRun not found",
                )
                await incoming.ack()
                return

            wf_run = (
                await session.execute(
                    select(WorkflowRun)
                    .where(WorkflowRun.id == tr.workflow_run_id)
                    .with_for_update()
                )
            ).scalar_one()

            if wf_run.cancel_requested_at is not None:
                if tr.state in {TaskRunState.PENDING, TaskRunState.QUEUED, TaskRunState.RETRY_WAIT}:
                    transition_task_state(tr, TaskRunState.CANCELLED, now=now_utc)
                    await self._append_log(
                        session,
                        wf_run,
                        tr,
                        attempt_id=None,
                        event_type="task_cancelled",
                        level="INFO",
                        message="Cancelled prior to execution",
                        now_utc=now_utc,
                    )
                await incoming.ack()
                return

            # Consumer-side idempotency & stale dispatch check
            if tr.state != TaskRunState.QUEUED or msg.dispatch_attempt != tr.attempt_count + 1:
                self.metrics.duplicates_ignored_total += 1
                logger.info("worker_duplicate_ignored")
                await incoming.ack()
                return

            transition_task_state(tr, TaskRunState.RUNNING, now=now_utc)
            tr.attempt_count = msg.dispatch_attempt
            tr.current_lease_token = fence_token
            tr.lease_expires_at = lease_expires_at
            tr.claimed_by_worker_id = self.worker_db_id
            timeout_seconds = tr.timeout_seconds

            attempt = TaskAttempt(
                task_run_id=tr.id,
                worker_instance_id=self.worker_db_id,
                attempt_number=msg.dispatch_attempt,
                fence_token=fence_token,
                outcome=TaskAttemptOutcome.RUNNING,
                lease_expires_at=lease_expires_at,
                started_at=now_utc,
            )
            session.add(attempt)
            await session.flush()
            claimed_attempt_id = attempt.id

            # Load upstream dependency results for this node
            upstream_results = await self._load_upstream_results(
                session, wf_run.id, tr.task_definition_id
            )
            await self._append_log(
                session,
                wf_run,
                tr,
                attempt_id=attempt.id,
                event_type="task_started",
                level="INFO",
                message=f"Worker {self.worker_key} started attempt {msg.dispatch_attempt}",
                now_utc=now_utc,
            )

            claimed_ctx = TaskContext(
                workspace_id=tr.workspace_id,
                workflow_run_id=wf_run.id,
                task_run_id=tr.id,
                attempt_id=attempt.id,
                attempt_number=msg.dispatch_attempt,
                node_key=tr.node_key,
                worker_id=self.worker_key,
                upstream_results=upstream_results,
                execution_idempotency_key=tr.execution_key,
            )

        assert claimed_ctx is not None and claimed_attempt_id is not None
        logger.info("worker_task_started")

        # 2. Execute registered Python task outside DB transaction with lease renewal
        started_perf = perf_counter()
        exec_task = asyncio.create_task(
            self._execute_registered(msg.task_type, msg.config, claimed_ctx, timeout_seconds)
        )
        cancel_stop = asyncio.Event()
        renew_task = asyncio.create_task(
            self._lease_renewal_loop(
                db, msg.task_run_id, msg.workflow_run_id, fence_token, exec_task, cancel_stop
            )
        )

        outcome: TaskAttemptOutcome
        result_payload: dict[str, Any] | None = None
        error_summary: str | None = None
        non_retryable_flag = False

        try:
            result_payload = await exec_task
            outcome = TaskAttemptOutcome.SUCCEEDED
        except asyncio.CancelledError:
            outcome = TaskAttemptOutcome.CANCELLED
            error_summary = "Task cancelled cooperatively"
        except TimeoutError:
            outcome = TaskAttemptOutcome.TIMED_OUT
            error_summary = f"Task timed out after {timeout_seconds}s"
        except (UnknownTaskTypeError, ValidationError, NonRetryableTaskError) as exc:
            outcome = TaskAttemptOutcome.FAILED
            non_retryable_flag = True
            error_summary = f"{type(exc).__name__}: {str(exc)[:300]}"
        except Exception as exc:
            outcome = TaskAttemptOutcome.FAILED
            error_summary = f"{type(exc).__name__}: {str(exc)[:300]}"
        finally:
            cancel_stop.set()
            renew_task.cancel()
            try:
                await renew_task
            except asyncio.CancelledError:
                pass

        duration_ms = round((perf_counter() - started_perf) * 1000.0, 2)

        # 3. Fenced DB commit BEFORE RabbitMQ ACK
        finish_utc = self.clock()
        async with db.transaction() as session:
            tr_locked = (
                await session.execute(
                    select(TaskRun)
                    .where(
                        TaskRun.id == msg.task_run_id,
                        TaskRun.state == TaskRunState.RUNNING,
                        TaskRun.current_lease_token == fence_token,
                    )
                    .with_for_update()
                )
            ).scalar_one_or_none()

            if tr_locked is None:
                # Lease expired or superseded by another attempt -> fenced!
                self.metrics.stale_fenced_total += 1
                logger.warning("worker_stale_attempt_fenced")
                await incoming.ack()
                return

            attempt_row = (
                await session.execute(
                    select(TaskAttempt).where(TaskAttempt.id == claimed_attempt_id)
                )
            ).scalar_one()
            attempt_row.outcome = outcome
            attempt_row.finished_at = finish_utc
            attempt_row.result_payload = result_payload
            attempt_row.error_message = error_summary

            wf_run = (
                await session.execute(
                    select(WorkflowRun)
                    .where(WorkflowRun.id == tr_locked.workflow_run_id)
                    .with_for_update()
                )
            ).scalar_one()

            tr_locked.current_lease_token = None
            tr_locked.lease_expires_at = None

            if outcome == TaskAttemptOutcome.SUCCEEDED:
                transition_task_state(tr_locked, TaskRunState.SUCCEEDED, now=finish_utc)
                tr_locked.result_payload = result_payload
                tr_locked.error_summary = None
                self.metrics.tasks_completed_total += 1
                await self._append_log(
                    session,
                    wf_run,
                    tr_locked,
                    attempt_id=claimed_attempt_id,
                    event_type="task_succeeded",
                    level="INFO",
                    message=f"Succeeded in {duration_ms}ms",
                    now_utc=finish_utc,
                )
                logger.info("worker_task_succeeded")
            elif outcome == TaskAttemptOutcome.CANCELLED or wf_run.cancel_requested_at is not None:
                transition_task_state(tr_locked, TaskRunState.CANCELLED, now=finish_utc)
                tr_locked.error_summary = error_summary or "Cancelled"
                self.metrics.tasks_cancelled_total += 1
                await self._append_log(
                    session,
                    wf_run,
                    tr_locked,
                    attempt_id=claimed_attempt_id,
                    event_type="task_cancelled",
                    level="WARNING",
                    message="Task execution cancelled",
                    now_utc=finish_utc,
                )
                logger.info("worker_task_cancelled")
            else:
                if non_retryable_flag:
                    tr_locked.non_retryable = True
                tr_locked.error_summary = error_summary
                if is_retry_eligible(tr_locked):
                    transition_task_state(tr_locked, TaskRunState.RETRY_WAIT, now=finish_utc)
                    tr_locked.next_retry_at = compute_next_retry_at(tr_locked, now=finish_utc)
                    self.metrics.tasks_retried_total += 1
                    await self._append_log(
                        session,
                        wf_run,
                        tr_locked,
                        attempt_id=claimed_attempt_id,
                        event_type="task_retry_wait",
                        level="WARNING",
                        message=f"Scheduled retry after failure: {error_summary}",
                        now_utc=finish_utc,
                    )
                    logger.warning("worker_task_retried")
                else:
                    transition_task_state(tr_locked, TaskRunState.FAILED, now=finish_utc)
                    self.metrics.tasks_failed_total += 1
                    await self._append_log(
                        session,
                        wf_run,
                        tr_locked,
                        attempt_id=claimed_attempt_id,
                        event_type="task_failed",
                        level="ERROR",
                        message=f"Task failed permanently: {error_summary}",
                        now_utc=finish_utc,
                    )
                    logger.error("worker_task_failed")

        # 4. Commit succeeded -> safe to ACK RabbitMQ message
        await incoming.ack()

    async def _execute_registered(
        self,
        task_type: str,
        raw_config: dict[str, Any],
        ctx: TaskContext,
        timeout_seconds: int,
    ) -> dict[str, Any]:
        spec = self.registry.get(task_type)
        effective_timeout = min(timeout_seconds, spec.default_timeout_seconds)
        return await self.executor.execute(spec, raw_config, ctx, timeout_seconds=effective_timeout)

    async def _lease_renewal_loop(
        self,
        db: DatabaseManager,
        task_run_id: uuid.UUID,
        workflow_run_id: uuid.UUID,
        fence_token: uuid.UUID,
        exec_task: asyncio.Task[dict[str, Any]],
        stop_event: asyncio.Event,
    ) -> None:
        while not stop_event.is_set():
            try:
                await asyncio.wait_for(
                    stop_event.wait(),
                    timeout=self.settings.worker_lease_renew_interval_seconds,
                )
                return
            except TimeoutError:
                pass
            now_utc = self.clock()
            new_expiry = now_utc + timedelta(seconds=self.settings.worker_lease_duration_seconds)
            try:
                async with db.transaction() as session:
                    updated = (
                        await session.execute(
                            update(TaskRun)
                            .where(
                                TaskRun.id == task_run_id,
                                TaskRun.state == TaskRunState.RUNNING,
                                TaskRun.current_lease_token == fence_token,
                            )
                            .values(lease_expires_at=new_expiry)
                            .returning(TaskRun.id)
                        )
                    ).scalar_one_or_none()
                    if updated is None:
                        exec_task.cancel()
                        return
                    cancel_at = (
                        await session.execute(
                            select(WorkflowRun.cancel_requested_at).where(
                                WorkflowRun.id == workflow_run_id
                            )
                        )
                    ).scalar_one_or_none()
                    if cancel_at is not None:
                        exec_task.cancel()
                        return
            except Exception:
                # Transient DB blip; next renewal or lease expiry handles recovery.
                pass

    async def _load_upstream_results(
        self, session: Any, workflow_run_id: uuid.UUID, task_definition_id: uuid.UUID
    ) -> dict[str, dict[str, Any]]:
        parent_ids = list(
            (
                await session.execute(
                    select(TaskDependency.upstream_task_id).where(
                        TaskDependency.downstream_task_id == task_definition_id
                    )
                )
            )
            .scalars()
            .all()
        )
        if not parent_ids:
            return {}
        rows = (
            await session.execute(
                select(TaskDefinition.node_key, TaskRun.result_payload)
                .join(TaskDefinition, TaskDefinition.id == TaskRun.task_definition_id)
                .where(
                    TaskRun.workflow_run_id == workflow_run_id,
                    TaskRun.task_definition_id.in_(parent_ids),
                    TaskRun.state == TaskRunState.SUCCEEDED,
                )
            )
        ).all()
        return {str(node_key): dict(payload or {}) for node_key, payload in rows}

    async def _handle_dead_letter(
        self,
        db: DatabaseManager,
        broker: RabbitMQBroker,
        *,
        incoming: AbstractIncomingMessage,
        reason: str,
        event_id: uuid.UUID | None,
        task_run_id: uuid.UUID | None,
    ) -> None:
        routing_key = incoming.routing_key or "unknown"
        async with db.transaction() as session:
            await self._record_dlq_row(
                session,
                event_id=event_id,
                task_run_id=task_run_id,
                routing_key=routing_key,
                reason=reason,
            )
        try:
            await broker.publish_dead_letter(
                body=incoming.body,
                message_id=incoming.message_id,
                headers={"x-failure-reason": reason, "x-original-routing-key": routing_key},
            )
        except Exception:
            pass
        self.metrics.dead_lettered_total += 1
        logger.warning("worker_dead_lettered")

    async def _record_dlq_row(
        self,
        session: Any,
        *,
        event_id: uuid.UUID | None,
        task_run_id: uuid.UUID | None,
        routing_key: str,
        reason: str,
    ) -> None:
        session.add(
            DeadLetterEvent(
                event_id=event_id,
                task_run_id=task_run_id,
                original_routing_key=routing_key[:120],
                failure_reason=reason[:500],
                delivery_info={"source": "worker", "worker_key": self.worker_key},
                failed_at=self.clock(),
            )
        )

    async def _append_log(
        self,
        session: Any,
        wf_run: WorkflowRun,
        tr: TaskRun,
        *,
        attempt_id: uuid.UUID | None,
        event_type: str,
        level: str,
        message: str,
        now_utc: datetime,
    ) -> None:
        wf_run.last_event_seq += 1
        safe_msg = redact_text(message)
        session.add(
            TaskExecutionLog(
                workspace_id=tr.workspace_id,
                workflow_run_id=wf_run.id,
                task_run_id=tr.id,
                task_attempt_id=attempt_id,
                sequence=wf_run.last_event_seq,
                event_type=event_type,
                level=level,
                message=safe_msg,
                payload={
                    "node_key": tr.node_key,
                    "state": tr.state.value,
                    "worker_key": self.worker_key,
                },
                created_at=now_utc,
            )
        )
        ev_map = {
            "task_started": "task.started",
            "task_succeeded": "task.succeeded",
            "task_failed": "task.failed",
            "task_retry_wait": "task.retry_scheduled",
            "task_cancelled": "task.cancelled",
        }
        lifecycle_type = ev_map.get(event_type, "log.created")
        await emit_lifecycle_event(
            session,
            event_type=lifecycle_type,  # type: ignore[arg-type]
            stream_key=f"run:{wf_run.id}",
            workspace_id=tr.workspace_id,
            workflow_id=wf_run.workflow_id,
            workflow_run_id=wf_run.id,
            task_run_id=tr.id,
            task_attempt_id=attempt_id,
            worker_id=self.worker_key,
            payload={
                "node_key": tr.node_key,
                "state": tr.state.value,
                "level": level,
                "message": safe_msg,
                "log_sequence": wf_run.last_event_seq,
            },
            created_at=now_utc,
        )
