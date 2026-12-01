"""Real PostgreSQL integration tests for Phase 06 Scheduler, Outbox, Cron, and Concurrency."""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import pytest
from pydantic import SecretStr
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import Settings
from app.db.models import (
    MisfirePolicy,
    OutboxEvent,
    SchedulerInstance,
    TaskPriority,
    TaskRun,
    TaskRunState,
    WorkflowRun,
    WorkflowRunState,
    WorkflowSchedule,
    Workspace,
)
from app.db.session import DatabaseManager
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
async def sched_db() -> tuple[DatabaseManager, Settings]:
    base_url = Settings().database_url.get_secret_value()
    temp_db = f"taskflowx_sched_test_{uuid.uuid4().hex[:10]}"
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
        scheduler_batch_size=50,
        scheduler_global_concurrency=50,
        scheduler_workspace_concurrency=20,
        scheduler_workflow_concurrency=10,
    )
    db = DatabaseManager(settings)
    try:
        yield db, settings
    finally:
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


async def test_dag_progression_outbox_completion_and_failure_skip(
    sched_db: tuple[DatabaseManager, Settings],
) -> None:
    db, settings = sched_db
    scheduler = SchedulerService(settings, instance_id="sched-test-1")

    # Setup diamond workflow: a -> {b, c} -> d
    async with db.transaction() as session:
        ws = Workspace(name="Sched WS", slug="sched-ws")
        session.add(ws)
        await session.flush()
        ws_id = ws.id

        wf = await WorkflowService.create_workflow(
            session,
            WorkflowCreate(
                workspace_id=ws.id,
                name="Diamond",
                dag_definition=WorkflowDagDefinition(
                    nodes=[
                        TaskNodeInput(
                            node_key="a",
                            display_name="A",
                            task_type="demo.a",
                            priority=TaskPriority.HIGH,
                        ),
                        TaskNodeInput(node_key="b", display_name="B", task_type="demo.b"),
                        TaskNodeInput(node_key="c", display_name="C", task_type="demo.c"),
                        TaskNodeInput(node_key="d", display_name="D", task_type="demo.d"),
                    ],
                    edges=[
                        TaskEdgeInput(upstream_node_key="a", downstream_node_key="b"),
                        TaskEdgeInput(upstream_node_key="a", downstream_node_key="c"),
                        TaskEdgeInput(upstream_node_key="b", downstream_node_key="d"),
                        TaskEdgeInput(upstream_node_key="c", downstream_node_key="d"),
                    ],
                ),
                publish=True,
            ),
        )
        run, _ = await RunService.create_run(
            session,
            wf,
            RunCreateRequest(),
            idempotency_key="diamond-1",
            actor_user_id=None,
        )
        run_id = run.id
        wf_id = wf.id

    # Tick 1: only root 'a' is QUEUED + 1 outbox event created
    s1 = await scheduler.run_tick(db)
    assert s1.tasks_dispatched == 1
    async with db.session() as session:
        tasks = {
            t.node_key: t
            for t in (
                await session.execute(select(TaskRun).where(TaskRun.workflow_run_id == run_id))
            )
            .scalars()
            .all()
        }
        assert tasks["a"].state == TaskRunState.QUEUED
        assert tasks["b"].state == TaskRunState.PENDING
        assert tasks["c"].state == TaskRunState.PENDING
        assert tasks["d"].state == TaskRunState.PENDING
        outbox = list(
            (await session.execute(select(OutboxEvent).where(OutboxEvent.workspace_id == ws_id)))
            .scalars()
            .all()
        )
        assert len(outbox) == 1
        assert outbox[0].payload["node_key"] == "a"
        assert outbox[0].topic == "tasks.high"

        hb = (
            await session.execute(
                select(SchedulerInstance).where(SchedulerInstance.instance_id == "sched-test-1")
            )
        ).scalar_one()
        assert hb.metrics_snapshot["outbox_events_created_total"] == 1

    # Controlled test fixture: mark 'a' SUCCEEDED
    async with db.transaction() as session:
        t_a = (
            await session.execute(
                select(TaskRun).where(TaskRun.workflow_run_id == run_id, TaskRun.node_key == "a")
            )
        ).scalar_one()
        t_a.state = TaskRunState.SUCCEEDED
        t_a.attempt_count = 1

    # Tick 2: 'b' and 'c' become QUEUED; 'd' stays PENDING
    s2 = await scheduler.run_tick(db)
    assert s2.tasks_dispatched == 2

    # Controlled test fixture: mark 'b' FAILED (exhausted), 'c' SUCCEEDED
    async with db.transaction() as session:
        t_b = (
            await session.execute(
                select(TaskRun).where(TaskRun.workflow_run_id == run_id, TaskRun.node_key == "b")
            )
        ).scalar_one()
        t_b.state = TaskRunState.FAILED
        t_c = (
            await session.execute(
                select(TaskRun).where(TaskRun.workflow_run_id == run_id, TaskRun.node_key == "c")
            )
        ).scalar_one()
        t_c.state = TaskRunState.SUCCEEDED

    # Tick 3: 'd' becomes SKIPPED and WorkflowRun aggregates to FAILED
    s3 = await scheduler.run_tick(db)
    assert s3.tasks_skipped == 1
    assert s3.runs_completed == 1
    async with db.session() as session:
        final_run = (
            await session.execute(select(WorkflowRun).where(WorkflowRun.id == run_id))
        ).scalar_one()
        assert final_run.state == WorkflowRunState.FAILED

        # Verify unique outbox idempotency key rejects duplicates
        with pytest.raises(IntegrityError):
            session.add(
                OutboxEvent(
                    workspace_id=ws_id,
                    aggregate_type="task_run",
                    aggregate_id=uuid.uuid4(),
                    topic="tasks.normal",
                    idempotency_key=f"task_dispatch:{t_a.id}:1",
                    payload={"dup": True},
                )
            )
            await session.flush()
    assert wf_id is not None


async def test_concurrent_schedulers_cron_dedup_concurrency_limits_and_cancellation(
    sched_db: tuple[DatabaseManager, Settings],
) -> None:
    db, base_settings = sched_db
    # Enforce workflow concurrency = 1 to test concurrency limit
    limited_settings = Settings(
        database_url=base_settings.database_url,
        scheduler_batch_size=50,
        scheduler_global_concurrency=50,
        scheduler_workspace_concurrency=50,
        scheduler_workflow_concurrency=1,
    )
    now = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
    sched_a = SchedulerService(limited_settings, instance_id="sched-a", clock=lambda: now)
    sched_b = SchedulerService(limited_settings, instance_id="sched-b", clock=lambda: now)

    async with db.transaction() as session:
        ws = Workspace(name="Conc WS", slug="conc-ws")
        session.add(ws)
        await session.flush()
        wf = await WorkflowService.create_workflow(
            session,
            WorkflowCreate(
                workspace_id=ws.id,
                name="Parallel2",
                dag_definition=WorkflowDagDefinition(
                    nodes=[
                        TaskNodeInput(node_key="p1", display_name="P1", task_type="demo.p1"),
                        TaskNodeInput(node_key="p2", display_name="P2", task_type="demo.p2"),
                    ],
                    edges=[],
                ),
                publish=True,
            ),
        )
        assert wf.published_version_id is not None
        schedule = WorkflowSchedule(
            workspace_id=ws.id,
            workflow_id=wf.id,
            workflow_version_id=wf.published_version_id,
            name="due-now",
            cron_expression="0 * * * *",
            timezone="UTC",
            misfire_policy=MisfirePolicy.FIRE_ONCE,
            enabled=True,
            next_fire_at=now - timedelta(minutes=1),
        )
        session.add(schedule)
        await session.flush()
        wf_id = wf.id

    # Two concurrent schedulers race on the same due schedule & run!
    res_a, res_b = await asyncio.gather(sched_a.run_tick(db), sched_b.run_tick(db))
    # Exactly 1 cron run created, and workflow_concurrency=1 caps dispatch to 1 task!
    assert res_a.cron_runs_created + res_b.cron_runs_created == 1
    assert res_a.tasks_dispatched + res_b.tasks_dispatched == 1

    async with db.session() as session:
        runs = list(
            (await session.execute(select(WorkflowRun).where(WorkflowRun.workflow_id == wf_id)))
            .scalars()
            .all()
        )
        assert len(runs) == 1
        run_id = runs[0].id
        outbox_count = len((await session.execute(select(OutboxEvent))).scalars().all())
        assert outbox_count == 1

    # Request cancellation while p2 is still PENDING; scheduler cancels p2 without dispatching it
    async with db.transaction() as session:
        run = (
            await session.execute(select(WorkflowRun).where(WorkflowRun.id == run_id))
        ).scalar_one()
        run.cancel_requested_at = now
        # Also mark p1 SUCCEEDED so no RUNNING/QUEUED tasks remain after p2 is cancelled
        p1 = (
            await session.execute(
                select(TaskRun).where(TaskRun.workflow_run_id == run_id, TaskRun.node_key == "p1")
            )
        ).scalar_one()
        p1.state = TaskRunState.SUCCEEDED

    await sched_a.run_tick(db)
    async with db.session() as session:
        run_after = (
            await session.execute(select(WorkflowRun).where(WorkflowRun.id == run_id))
        ).scalar_one()
        p2_after = (
            await session.execute(
                select(TaskRun).where(TaskRun.workflow_run_id == run_id, TaskRun.node_key == "p2")
            )
        ).scalar_one()
        assert p2_after.state == TaskRunState.CANCELLED
        assert run_after.state == WorkflowRunState.CANCELLED


async def test_retry_wait_requeue_by_scheduler(
    sched_db: tuple[DatabaseManager, Settings],
) -> None:
    db, settings = sched_db
    now = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
    scheduler = SchedulerService(settings, instance_id="sched-retry", clock=lambda: now)

    async with db.transaction() as session:
        ws = Workspace(name="Retry WS", slug="retry-ws")
        session.add(ws)
        await session.flush()
        wf = await WorkflowService.create_workflow(
            session,
            WorkflowCreate(
                workspace_id=ws.id,
                name="RetryWF",
                dag_definition=WorkflowDagDefinition(
                    nodes=[TaskNodeInput(node_key="r1", display_name="R1", task_type="demo.r1")],
                    edges=[],
                ),
                publish=True,
            ),
        )
        run, _ = await RunService.create_run(
            session, wf, RunCreateRequest(), idempotency_key="r1", actor_user_id=None
        )
        run_id = run.id
        # Simulate worker reporting attempt 1 in RETRY_WAIT due now
        tr = (
            await session.execute(select(TaskRun).where(TaskRun.workflow_run_id == run_id))
        ).scalar_one()
        tr.state = TaskRunState.RETRY_WAIT
        tr.attempt_count = 1
        tr.max_attempts = 3
        tr.next_retry_at = now - timedelta(seconds=1)

    summary = await scheduler.run_tick(db)
    assert summary.retries_dispatched == 1
    async with db.session() as session:
        tr_after = (
            await session.execute(select(TaskRun).where(TaskRun.workflow_run_id == run_id))
        ).scalar_one()
        assert tr_after.state == TaskRunState.QUEUED
        outbox = (await session.execute(select(OutboxEvent))).scalar_one()
        assert outbox.idempotency_key == f"task_dispatch:{tr_after.id}:2"
