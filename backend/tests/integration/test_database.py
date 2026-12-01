"""Real PostgreSQL integration tests for Phase 04 schema, migrations, and services."""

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
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import Settings
from app.core.security import hash_password
from app.db.models import (
    AuditLog,
    IdempotencyKey,
    MisfirePolicy,
    OutboxEvent,
    OutboxStatus,
    Role,
    TaskAttempt,
    TaskAttemptOutcome,
    TaskExecutionLog,
    TaskPriority,
    TaskRun,
    TaskRunState,
    TriggerType,
    User,
    WorkerInstance,
    WorkerStatus,
    Workflow,
    WorkflowRun,
    WorkflowRunState,
    WorkflowSchedule,
    Workspace,
    WorkspaceMembership,
)
from app.db.session import DatabaseManager
from app.schemas.workflow import (
    TaskEdgeInput,
    TaskNodeInput,
    WorkflowCreate,
    WorkflowDagDefinition,
)
from app.services.workflow_service import (
    WorkflowConflictError,
    WorkflowNotFoundError,
    WorkflowService,
)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.getenv("TASKFLOWX_INTEGRATION") != "1", reason="Real services not enabled"
    ),
]

BACKEND_DIR = Path(__file__).resolve().parents[2]
EXPECTED_TABLES = {
    "users",
    "roles",
    "workspaces",
    "workspace_memberships",
    "workflows",
    "workflow_versions",
    "task_definitions",
    "task_dependencies",
    "workflow_runs",
    "task_runs",
    "task_attempts",
    "worker_instances",
    "workflow_schedules",
    "task_execution_logs",
    "outbox_events",
    "audit_logs",
    "idempotency_keys",
    "refresh_sessions",
    "scheduler_instances",
    "dead_letter_events",
    "stream_cursors",
    "execution_events",
}


def _replace_db_name(url: str, db_name: str) -> str:
    parsed = urlsplit(url)
    return urlunsplit((parsed.scheme, parsed.netloc, f"/{db_name}", parsed.query, parsed.fragment))


@pytest.fixture
async def test_db_url() -> str:
    """Create a disposable PostgreSQL database, run Alembic upgrade, and tear down."""
    base_url = Settings().database_url.get_secret_value()
    temp_db = f"taskflowx_test_{uuid.uuid4().hex[:12]}"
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

    try:
        yield target_url
    finally:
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


async def test_migration_upgrade_downgrade_cycle(test_db_url: str) -> None:
    env = os.environ.copy()
    env["TASKFLOWX_DATABASE_URL"] = test_db_url

    engine = create_async_engine(test_db_url)
    async with engine.connect() as conn:
        tables = await conn.run_sync(lambda sync_conn: set(inspect(sync_conn).get_table_names()))
    assert EXPECTED_TABLES.issubset(tables)
    assert "alembic_version" in tables

    await asyncio.to_thread(
        subprocess.run,
        [sys.executable, "-m", "alembic", "downgrade", "base"],
        cwd=BACKEND_DIR,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    async with engine.connect() as conn:
        tables_after_down = await conn.run_sync(
            lambda sync_conn: set(inspect(sync_conn).get_table_names())
        )
    assert EXPECTED_TABLES.isdisjoint(tables_after_down)

    await asyncio.to_thread(
        subprocess.run,
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_DIR,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    async with engine.connect() as conn:
        tables_after_up = await conn.run_sync(
            lambda sync_conn: set(inspect(sync_conn).get_table_names())
        )
    assert EXPECTED_TABLES.issubset(tables_after_up)
    await engine.dispose()


async def test_database_connectivity_crud_and_relationships(test_db_url: str) -> None:
    settings = Settings(database_url=SecretStr(test_db_url))
    db = DatabaseManager(settings)
    try:
        async with db.transaction() as session:
            assert (await session.execute(text("SELECT 1"))).scalar_one() == 1

            role = Role(name="admin", description="Admin", permissions={"all": True})
            user = User(
                email="arch@taskflowx.local",
                username="arch",
                full_name="Architect",
                password_hash=hash_password("secret-123"),
            )
            session.add_all([role, user])
            await session.flush()

            workspace = Workspace(name="Core", slug="core", created_by_user_id=user.id)
            session.add(workspace)
            await session.flush()

            membership = WorkspaceMembership(
                workspace_id=workspace.id, user_id=user.id, role_id=role.id
            )
            session.add(membership)

            dag = WorkflowDagDefinition(
                nodes=[
                    TaskNodeInput(
                        node_key="extract",
                        display_name="Extract",
                        task_type="demo.extract",
                        priority=TaskPriority.HIGH,
                    ),
                    TaskNodeInput(
                        node_key="load",
                        display_name="Load",
                        task_type="demo.load",
                    ),
                ],
                edges=[TaskEdgeInput(upstream_node_key="extract", downstream_node_key="load")],
            )
            workflow = await WorkflowService.create_workflow(
                session,
                WorkflowCreate(
                    workspace_id=workspace.id,
                    name="ETL",
                    dag_definition=dag,
                    publish=True,
                    created_by_user_id=user.id,
                ),
            )
            assert workflow.published_version_id is not None
            version = await WorkflowService.get_workflow_version(
                session, workspace.id, workflow.published_version_id
            )
            assert len(version.task_definitions) == 2
            assert len(version.task_dependencies) == 1

            schedule = WorkflowSchedule(
                workspace_id=workspace.id,
                workflow_id=workflow.id,
                workflow_version_id=version.id,
                name="hourly",
                cron_expression="0 * * * *",
                timezone="UTC",
                misfire_policy=MisfirePolicy.FIRE_ONCE,
                next_fire_at=datetime.now(UTC) + timedelta(hours=1),
            )
            worker = WorkerInstance(
                worker_key="w-1",
                hostname="host-1",
                capabilities={"queues": ["HIGH", "NORMAL"]},
                max_concurrency=4,
                status=WorkerStatus.ONLINE,
            )
            session.add_all([schedule, worker])
            await session.flush()

            run = WorkflowRun(
                workspace_id=workspace.id,
                workflow_id=workflow.id,
                workflow_version_id=version.id,
                schedule_id=schedule.id,
                scheduled_for=datetime.now(UTC),
                trigger_type=TriggerType.SCHEDULE,
                state=WorkflowRunState.RUNNING,
                created_by_user_id=user.id,
            )
            session.add(run)
            await session.flush()

            task_def = version.task_definitions[0]
            task_run = TaskRun(
                workspace_id=workspace.id,
                workflow_run_id=run.id,
                task_definition_id=task_def.id,
                node_key=task_def.node_key,
                execution_key=f"{run.id}:{task_def.node_key}",
                state=TaskRunState.RUNNING,
                attempt_count=1,
                current_lease_token=uuid.uuid4(),
                lease_expires_at=datetime.now(UTC) + timedelta(minutes=5),
                claimed_by_worker_id=worker.id,
            )
            session.add(task_run)
            await session.flush()

            attempt = TaskAttempt(
                task_run_id=task_run.id,
                worker_instance_id=worker.id,
                attempt_number=1,
                fence_token=uuid.uuid4(),
                outcome=TaskAttemptOutcome.RUNNING,
                lease_expires_at=datetime.now(UTC) + timedelta(minutes=5),
            )
            session.add(attempt)
            await session.flush()

            session.add_all(
                [
                    TaskExecutionLog(
                        workspace_id=workspace.id,
                        workflow_run_id=run.id,
                        task_run_id=task_run.id,
                        task_attempt_id=attempt.id,
                        sequence=1,
                        event_type="task_started",
                        level="INFO",
                        message="Started task",
                        payload={"node": task_def.node_key},
                    ),
                    OutboxEvent(
                        workspace_id=workspace.id,
                        aggregate_type="task_run",
                        aggregate_id=task_run.id,
                        topic="tasks.high",
                        payload={"task_run_id": str(task_run.id)},
                        status=OutboxStatus.PENDING,
                    ),
                    AuditLog(
                        workspace_id=workspace.id,
                        actor_user_id=user.id,
                        action="workflow_created",
                        resource_type="workflow",
                        resource_id=workflow.id,
                    ),
                    IdempotencyKey(
                        workspace_id=workspace.id,
                        scope="manual_run",
                        idempotency_key="req-123",
                        request_hash="abc123",
                        expires_at=datetime.now(UTC) + timedelta(hours=24),
                    ),
                ]
            )
    finally:
        await db.dispose()


async def test_fk_unique_rollback_isolation_versioning_and_duplicate_prevention(
    test_db_url: str,
) -> None:
    settings = Settings(database_url=SecretStr(test_db_url))
    db = DatabaseManager(settings)
    try:
        # 1. Foreign key constraint violation
        with pytest.raises(IntegrityError):
            async with db.transaction() as session:
                session.add(
                    Workflow(
                        workspace_id=uuid.uuid4(),
                        name="orphan",
                        draft_definition={},
                    )
                )

        # 2. Transaction rollback leaves no partial rows
        with pytest.raises(RuntimeError, match="abort"):
            async with db.transaction() as session:
                session.add(Workspace(name="RollbackWS", slug="rollback-ws"))
                await session.flush()
                raise RuntimeError("abort")

        async with db.session() as session:
            found = (
                await session.execute(
                    text("SELECT count(*) FROM workspaces WHERE slug = 'rollback-ws'")
                )
            ).scalar_one()
            assert found == 0

        # 3. Setup two workspaces for isolation, versioning, and uniqueness tests
        async with db.transaction() as session:
            ws_a = Workspace(name="Workspace A", slug="ws-a")
            ws_b = Workspace(name="Workspace B", slug="ws-b")
            u1 = User(
                email="dup@taskflowx.local",
                username="dup1",
                full_name="Dup One",
                password_hash=hash_password("pass1"),
            )
            session.add_all([ws_a, ws_b, u1])
            await session.flush()

            wf = await WorkflowService.create_workflow(
                session,
                WorkflowCreate(
                    workspace_id=ws_a.id,
                    name="Versioned",
                    dag_definition=WorkflowDagDefinition(
                        nodes=[TaskNodeInput(node_key="n1", display_name="N1", task_type="demo.a")],
                        edges=[],
                    ),
                    publish=True,
                ),
            )
            v1_id = wf.published_version_id
            assert v1_id is not None

            # Publish v2 and verify v1 remains intact
            v2 = await WorkflowService.publish_draft(
                session, ws_a.id, wf.id, expected_lock_version=wf.lock_version
            )
            assert v2.version_number == 2
            assert wf.published_version_id == v2.id
            v1 = await WorkflowService.get_workflow_version(session, ws_a.id, v1_id)
            assert v1.version_number == 1

            # Optimistic concurrency mismatch
            with pytest.raises(WorkflowConflictError):
                await WorkflowService.publish_draft(
                    session, ws_a.id, wf.id, expected_lock_version=999
                )

            # Workspace isolation: ws_b cannot read ws_a's workflow or version
            with pytest.raises(WorkflowNotFoundError):
                await WorkflowService.get_workflow(session, ws_b.id, wf.id)
            with pytest.raises(WorkflowNotFoundError):
                await WorkflowService.get_workflow_version(session, ws_b.id, v2.id)

            ws_a_id = ws_a.id
            wf_id = wf.id
            v2_id = v2.id
            task_def_id = v2.task_definitions[0].id

        # 4. Unique constraint on User.email
        with pytest.raises(IntegrityError):
            async with db.transaction() as session:
                session.add(
                    User(
                        email="dup@taskflowx.local",
                        username="dup2",
                        full_name="Dup Two",
                        password_hash=hash_password("pass2"),
                    )
                )

        # 5. Duplicate execution prevention (WorkflowRun idempotency & TaskRun execution_key)
        async with db.transaction() as session:
            run = WorkflowRun(
                workspace_id=ws_a_id,
                workflow_id=wf_id,
                workflow_version_id=v2_id,
                trigger_type=TriggerType.MANUAL,
                idempotency_key="idem-1",
            )
            session.add(run)
            await session.flush()
            run_id = run.id
            session.add(
                TaskRun(
                    workspace_id=ws_a_id,
                    workflow_run_id=run_id,
                    task_definition_id=task_def_id,
                    node_key="n1",
                    execution_key="exec-unique-1",
                )
            )

        with pytest.raises(IntegrityError):
            async with db.transaction() as session:
                session.add(
                    WorkflowRun(
                        workspace_id=ws_a_id,
                        workflow_id=wf_id,
                        workflow_version_id=v2_id,
                        trigger_type=TriggerType.MANUAL,
                        idempotency_key="idem-1",
                    )
                )

        with pytest.raises(IntegrityError):
            async with db.transaction() as session:
                session.add(
                    TaskRun(
                        workspace_id=ws_a_id,
                        workflow_run_id=run_id,
                        task_definition_id=task_def_id,
                        node_key="n2",
                        execution_key="exec-unique-1",
                    )
                )
    finally:
        await db.dispose()
