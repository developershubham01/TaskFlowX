"""Real PostgreSQL + RabbitMQ integration tests for Phase 07 Dispatcher, Workers, and Recovery."""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import aio_pika
import pytest
from pydantic import SecretStr
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import Settings
from app.db.models import (
    DeadLetterEvent,
    OutboxEvent,
    OutboxStatus,
    TaskAttempt,
    TaskAttemptOutcome,
    TaskPriority,
    TaskRun,
    TaskRunState,
    WorkflowRun,
    WorkflowRunState,
    Workspace,
)
from app.db.session import DatabaseManager
from app.messaging.broker import RabbitMQBroker
from app.messaging.dispatcher import DispatcherService
from app.scheduler.service import SchedulerService
from app.schemas.run import RunCreateRequest
from app.schemas.workflow import (
    TaskEdgeInput,
    TaskNodeInput,
    WorkflowCreate,
    WorkflowDagDefinition,
)
from app.services.run_service import RunService
from app.services.workflow_service import WorkflowService
from app.worker.service import WorkerService

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.getenv("TASKFLOWX_INTEGRATION") != "1", reason="Real services not enabled"
    ),
]

BACKEND_DIR = Path(__file__).resolve().parents[2]


def _replace_db_name(url: str, db_name: str) -> str:
    parsed = urlsplit(url)
    return urlunsplit((parsed.scheme, parsed.netloc, f"/{db_name}", parsed.query, parsed.fragment))


@pytest.fixture
async def exec_env() -> tuple[DatabaseManager, RabbitMQBroker, Settings, str]:
    base = Settings()
    base_url = base.database_url.get_secret_value()
    temp_db = f"taskflowx_p7_{uuid.uuid4().hex[:10]}"
    prefix = f"test_{uuid.uuid4().hex[:8]}"
    admin_url = _replace_db_name(base_url, "postgres")
    target_url = _replace_db_name(base_url, temp_db)

    admin_engine = create_async_engine(admin_url, isolation_level="AUTOCOMMIT")
    async with admin_engine.connect() as conn:
        await conn.execute(text(f'CREATE DATABASE "{temp_db}"'))
    await admin_engine.dispose()

    env = os.environ.copy()
    env["TASKFLOWX_DATABASE_URL"] = target_url
    await asyncio.to_thread(
        subprocess.run,
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_DIR,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )

    settings = Settings(
        database_url=SecretStr(target_url),
        rabbitmq_url=base.rabbitmq_url,
        redis_url=base.redis_url,
        worker_concurrency=2,
        worker_lease_duration_seconds=10,
        worker_lease_renew_interval_seconds=2.0,
    )
    db = DatabaseManager(settings)
    broker = RabbitMQBroker(settings, prefetch_count=4, prefix=prefix)
    await broker.connect()
    try:
        yield db, broker, settings, prefix
    finally:
        await broker.cleanup_test_topology()
        await broker.close()
        await db.dispose()
        cleanup_engine = create_async_engine(admin_url, isolation_level="AUTOCOMMIT")
        async with cleanup_engine.connect() as conn:
            await conn.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = :db_name AND pid <> pg_backend_pid()"
                ),
                {"db_name": temp_db},
            )
            await conn.execute(text(f'DROP DATABASE IF EXISTS "{temp_db}"'))
        await cleanup_engine.dispose()


async def test_end_to_end_diamond_etl_parallel_workers_and_duplicate_delivery(
    exec_env: tuple[DatabaseManager, RabbitMQBroker, Settings, str],
) -> None:
    db, broker, settings, prefix = exec_env
    scheduler = SchedulerService(settings, instance_id="p7-sched")
    dispatcher = DispatcherService(settings, instance_id="p7-disp")
    w1 = WorkerService(settings, worker_key="p7-w1", queue_prefix=prefix)
    w2 = WorkerService(settings, worker_key="p7-w2", queue_prefix=prefix)

    async with db.transaction() as session:
        ws = Workspace(name="ETL WS", slug="etl-ws")
        session.add(ws)
        await session.flush()
        wf = await WorkflowService.create_workflow(
            session,
            WorkflowCreate(
                workspace_id=ws.id,
                name="Diamond ETL",
                dag_definition=WorkflowDagDefinition(
                    nodes=[
                        TaskNodeInput(
                            node_key="generate_data",
                            display_name="Gen",
                            task_type="demo.generate_records",
                            priority=TaskPriority.HIGH,
                            config={"record_count": 10},
                        ),
                        TaskNodeInput(
                            node_key="validate_records",
                            display_name="Val",
                            task_type="demo.validate_records",
                        ),
                        TaskNodeInput(
                            node_key="transform_records",
                            display_name="Trans",
                            task_type="demo.transform_records",
                            config={"multiplier": 2},
                        ),
                        TaskNodeInput(
                            node_key="aggregate_store",
                            display_name="Agg",
                            task_type="demo.aggregate_store",
                        ),
                        TaskNodeInput(
                            node_key="generate_report",
                            display_name="Rep",
                            task_type="demo.generate_report",
                        ),
                    ],
                    edges=[
                        TaskEdgeInput(
                            upstream_node_key="generate_data",
                            downstream_node_key="validate_records",
                        ),
                        TaskEdgeInput(
                            upstream_node_key="generate_data",
                            downstream_node_key="transform_records",
                        ),
                        TaskEdgeInput(
                            upstream_node_key="validate_records",
                            downstream_node_key="aggregate_store",
                        ),
                        TaskEdgeInput(
                            upstream_node_key="transform_records",
                            downstream_node_key="aggregate_store",
                        ),
                        TaskEdgeInput(
                            upstream_node_key="aggregate_store",
                            downstream_node_key="generate_report",
                        ),
                    ],
                ),
                publish=True,
            ),
        )
        run, _ = await RunService.create_run(
            session, wf, RunCreateRequest(), idempotency_key="etl-1", actor_user_id=None
        )
        run_id = run.id

    # Drive 4 waves: [generate_data] -> [validate, transform] -> [aggregate] -> [report]
    for _ in range(5):
        await scheduler.run_tick(db)
        await dispatcher.run_tick(db, broker)
        # Drain all available messages across w1 and w2 concurrently
        msgs: list[tuple[WorkerService, aio_pika.abc.AbstractIncomingMessage]] = []
        for idx in range(4):
            worker = w1 if idx % 2 == 0 else w2
            m = await worker.poll_one_message(broker)
            if m is not None:
                msgs.append((worker, m))
        if msgs:
            await asyncio.gather(*(w.process_incoming(db, broker, m) for w, m in msgs))

    # Final reconciliation tick
    await scheduler.run_tick(db)

    async with db.session() as session:
        final_run = (
            await session.execute(select(WorkflowRun).where(WorkflowRun.id == run_id))
        ).scalar_one()
        assert final_run.state == WorkflowRunState.SUCCEEDED
        tasks = {
            t.node_key: t
            for t in (
                await session.execute(select(TaskRun).where(TaskRun.workflow_run_id == run_id))
            )
            .scalars()
            .all()
        }
        assert all(t.state == TaskRunState.SUCCEEDED for t in tasks.values())
        assert tasks["generate_report"].result_payload is not None
        assert tasks["generate_report"].result_payload["total_records"] == 10
        assert tasks["generate_report"].result_payload["total_value"] == 1100

        # Simulate duplicate delivery of already-completed task -> ignored safely!
        outbox_gen = (
            await session.execute(
                select(OutboxEvent).where(OutboxEvent.aggregate_id == tasks["generate_data"].id)
            )
        ).scalar_one()
        await broker.publish_task_event(
            routing_key=outbox_gen.topic,
            payload=outbox_gen.payload,
            message_id=str(outbox_gen.id),
        )

    dup_msg = await w1.poll_one_message(broker)
    assert dup_msg is not None
    await w1.process_incoming(db, broker, dup_msg)
    assert w1.metrics.duplicates_ignored_total == 1
    w1.executor.shutdown()
    w2.executor.shutdown()


async def test_retry_exhaustion_lease_expiry_fencing_and_dlq(
    exec_env: tuple[DatabaseManager, RabbitMQBroker, Settings, str],
) -> None:
    db, broker, settings, prefix = exec_env
    scheduler = SchedulerService(settings, instance_id="p7-sched-rec")
    dispatcher = DispatcherService(settings, instance_id="p7-disp-rec")
    w1 = WorkerService(settings, worker_key="p7-w-rec", queue_prefix=prefix)

    async with db.transaction() as session:
        ws = Workspace(name="Rec WS", slug="rec-ws")
        session.add(ws)
        await session.flush()
        wf = await WorkflowService.create_workflow(
            session,
            WorkflowCreate(
                workspace_id=ws.id,
                name="RetryDemo",
                dag_definition=WorkflowDagDefinition(
                    nodes=[
                        TaskNodeInput(
                            node_key="flaky",
                            display_name="Flaky",
                            task_type="demo.deterministic_failure_demo",
                            max_attempts=2,
                            retry_backoff_seconds=0,
                            config={"fail_until_attempt": 1},
                        )
                    ],
                    edges=[],
                ),
                publish=True,
            ),
        )
        run, _ = await RunService.create_run(
            session, wf, RunCreateRequest(), idempotency_key="retry-1", actor_user_id=None
        )
        run_id = run.id

    # Attempt 1 fails -> RETRY_WAIT; Attempt 2 succeeds -> SUCCEEDED!
    for _ in range(3):
        await scheduler.run_tick(db)
        await dispatcher.run_tick(db, broker)
        m = await w1.poll_one_message(broker)
        if m is not None:
            await w1.process_incoming(db, broker, m)
    await scheduler.run_tick(db)

    async with db.session() as session:
        final_run = (
            await session.execute(select(WorkflowRun).where(WorkflowRun.id == run_id))
        ).scalar_one()
        assert final_run.state == WorkflowRunState.SUCCEEDED
        tr = (
            await session.execute(select(TaskRun).where(TaskRun.workflow_run_id == run_id))
        ).scalar_one()
        assert tr.attempt_count == 2
        attempts = list(
            (
                await session.execute(
                    select(TaskAttempt)
                    .where(TaskAttempt.task_run_id == tr.id)
                    .order_by(TaskAttempt.attempt_number.asc())
                )
            )
            .scalars()
            .all()
        )
        assert attempts[0].outcome == TaskAttemptOutcome.FAILED
        assert attempts[1].outcome == TaskAttemptOutcome.SUCCEEDED

    # Test expired lease recovery & fencing: simulate a crashed worker holding an expired lease
    async with db.transaction() as session:
        tr_row = (
            await session.execute(select(TaskRun).where(TaskRun.workflow_run_id == run_id))
        ).scalar_one()
        tr_row.state = TaskRunState.RUNNING
        tr_row.attempt_count = 1
        tr_row.max_attempts = 3
        tr_row.current_lease_token = uuid.uuid4()
        tr_row.lease_expires_at = datetime.now(UTC) - timedelta(seconds=30)
        session.add(
            TaskAttempt(
                task_run_id=tr_row.id,
                attempt_number=99,
                fence_token=tr_row.current_lease_token,
                outcome=TaskAttemptOutcome.RUNNING,
                lease_expires_at=tr_row.lease_expires_at,
            )
        )

    await scheduler.run_tick(db)
    async with db.session() as session:
        tr_recovered = (
            await session.execute(select(TaskRun).where(TaskRun.workflow_run_id == run_id))
        ).scalar_one()
        assert tr_recovered.state == TaskRunState.RETRY_WAIT
        assert tr_recovered.current_lease_token is None

    # Test DLQ on malformed RabbitMQ message
    await broker.publish_task_event(
        routing_key="tasks.normal",
        payload={"malformed": True},
        message_id=str(uuid.uuid4()),
    )
    bad_msg = await w1.poll_one_message(broker)
    assert bad_msg is not None
    await w1.process_incoming(db, broker, bad_msg)
    assert w1.metrics.dead_lettered_total == 1

    async with db.session() as session:
        dlq_rows = list((await session.execute(select(DeadLetterEvent))).scalars().all())
        assert len(dlq_rows) == 1
        assert "Malformed task message" in dlq_rows[0].failure_reason

    # Test concurrent dispatcher crash recovery: expired CLAIMED row is reclaimed
    async with db.transaction() as session:
        ws2 = (await session.execute(select(Workspace))).scalar_one()
        session.add(
            OutboxEvent(
                workspace_id=ws2.id,
                aggregate_type="task_run",
                aggregate_id=uuid.uuid4(),
                topic="tasks.normal",
                idempotency_key="stale-claim-test",
                payload={"invalid": "payload"},
                status=OutboxStatus.CLAIMED,
                claim_owner="crashed-dispatcher",
                claim_expires_at=datetime.now(UTC) - timedelta(seconds=10),
            )
        )
    disp_res = await dispatcher.run_tick(db, broker)
    assert disp_res.dead_lettered == 1
    assert dispatcher.metrics.claims_recovered_total == 1

    w1.executor.shutdown()
