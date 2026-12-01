"""Idempotent development seed script for TaskFlowX (Phase 04).

Creates demo roles, users (with scrypt-hashed passwords), a workspace,
a diamond ETL workflow with task definitions and DAG dependencies,
and sample execution records. Safe to run multiple times.
"""

from __future__ import annotations

import asyncio
import os
import sys
import uuid
from datetime import timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

# Allow running from repository root or backend/
ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings  # noqa: E402
from app.core.event_loop import create_event_loop  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.db.base import utc_now  # noqa: E402
from app.db.models import (  # noqa: E402
    AuditLog,
    Role,
    TaskAttempt,
    TaskAttemptOutcome,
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
    Workspace,
    WorkspaceMembership,
)
from app.db.session import DatabaseManager  # noqa: E402
from app.schemas.workflow import (  # noqa: E402
    TaskEdgeInput,
    TaskNodeInput,
    WorkflowCreate,
    WorkflowDagDefinition,
)
from app.services.workflow_service import WorkflowService  # noqa: E402


async def _get_or_create_role(
    session: AsyncSession, name: str, description: str, permissions: dict[str, object]
) -> Role:
    role = (await session.execute(select(Role).where(Role.name == name))).scalar_one_or_none()
    if role is not None:
        return role
    role = Role(name=name, description=description, permissions=permissions)
    session.add(role)
    await session.flush()
    return role


async def _get_or_create_user(
    session: AsyncSession, email: str, username: str, full_name: str, password: str
) -> User:
    user = (await session.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if user is not None:
        return user
    user = User(
        email=email,
        username=username,
        full_name=full_name,
        password_hash=hash_password(password),
        is_active=True,
    )
    session.add(user)
    await session.flush()
    return user


async def seed_demo_data(session: AsyncSession) -> dict[str, str]:
    """Seed development data idempotently and return created/existing identifiers."""
    dev_password = os.getenv("TASKFLOWX_DEMO_PASSWORD") or "TaskFlowX-Dev-Only-ChangeMe!"

    admin_role = await _get_or_create_role(
        session,
        "admin",
        "Workspace administrator",
        {"workflows": ["read", "write", "publish"], "runs": ["read", "write", "cancel"]},
    )
    operator_role = await _get_or_create_role(
        session,
        "operator",
        "Workflow operator",
        {"workflows": ["read"], "runs": ["read", "write", "cancel"]},
    )
    viewer_role = await _get_or_create_role(
        session,
        "viewer",
        "Read-only workspace viewer",
        {"workflows": ["read"], "runs": ["read"]},
    )

    admin_user = await _get_or_create_user(
        session, "admin@taskflowx.local", "demo_admin", "Demo Admin", dev_password
    )
    operator_user = await _get_or_create_user(
        session, "operator@taskflowx.local", "demo_operator", "Demo Operator", dev_password
    )
    viewer_user = await _get_or_create_user(
        session, "viewer@taskflowx.local", "demo_viewer", "Demo Viewer", dev_password
    )

    workspace = (
        await session.execute(select(Workspace).where(Workspace.slug == "demo-workspace"))
    ).scalar_one_or_none()
    if workspace is None:
        workspace = Workspace(
            name="Demo Workspace",
            slug="demo-workspace",
            description="Default local development workspace for TaskFlowX",
            created_by_user_id=admin_user.id,
        )
        session.add(workspace)
        await session.flush()

    for user, role in [
        (admin_user, admin_role),
        (operator_user, operator_role),
        (viewer_user, viewer_role),
    ]:
        membership = (
            await session.execute(
                select(WorkspaceMembership).where(
                    WorkspaceMembership.workspace_id == workspace.id,
                    WorkspaceMembership.user_id == user.id,
                )
            )
        ).scalar_one_or_none()
        if membership is None:
            session.add(
                WorkspaceMembership(workspace_id=workspace.id, user_id=user.id, role_id=role.id)
            )

    workflow = (
        await session.execute(
            select(Workflow).where(
                Workflow.workspace_id == workspace.id,
                Workflow.name == "Demo ETL Pipeline",
            )
        )
    ).scalar_one_or_none()

    if workflow is None:
        dag = WorkflowDagDefinition(
            nodes=[
                TaskNodeInput(
                    node_key="generate_data",
                    display_name="Generate Demo Data",
                    task_type="demo.generate_records",
                    priority=TaskPriority.HIGH,
                    config={"record_count": 100},
                ),
                TaskNodeInput(
                    node_key="validate_records",
                    display_name="Validate Records",
                    task_type="demo.validate_records",
                    priority=TaskPriority.NORMAL,
                ),
                TaskNodeInput(
                    node_key="transform_records",
                    display_name="Transform Records",
                    task_type="demo.transform_records",
                    priority=TaskPriority.NORMAL,
                ),
                TaskNodeInput(
                    node_key="aggregate_store",
                    display_name="Aggregate and Store",
                    task_type="demo.aggregate_store",
                    priority=TaskPriority.NORMAL,
                ),
                TaskNodeInput(
                    node_key="generate_report",
                    display_name="Generate Report",
                    task_type="demo.generate_report",
                    priority=TaskPriority.LOW,
                ),
            ],
            edges=[
                TaskEdgeInput(
                    upstream_node_key="generate_data", downstream_node_key="validate_records"
                ),
                TaskEdgeInput(
                    upstream_node_key="generate_data", downstream_node_key="transform_records"
                ),
                TaskEdgeInput(
                    upstream_node_key="validate_records", downstream_node_key="aggregate_store"
                ),
                TaskEdgeInput(
                    upstream_node_key="transform_records", downstream_node_key="aggregate_store"
                ),
                TaskEdgeInput(
                    upstream_node_key="aggregate_store", downstream_node_key="generate_report"
                ),
            ],
        )
        workflow = await WorkflowService.create_workflow(
            session,
            WorkflowCreate(
                workspace_id=workspace.id,
                name="Demo ETL Pipeline",
                description="Bounded diamond ETL demo workflow",
                dag_definition=dag,
                publish=True,
                created_by_user_id=admin_user.id,
            ),
        )

    assert workflow.published_version_id is not None
    version = await WorkflowService.get_workflow_version(
        session, workspace.id, workflow.published_version_id
    )

    worker = (
        await session.execute(
            select(WorkerInstance).where(WorkerInstance.worker_key == "seed-worker-1")
        )
    ).scalar_one_or_none()
    if worker is None:
        worker = WorkerInstance(
            worker_key="seed-worker-1",
            hostname="local-dev-host",
            capabilities={"queues": ["HIGH", "NORMAL", "LOW"]},
            max_concurrency=4,
            active_tasks=0,
            status=WorkerStatus.ONLINE,
        )
        session.add(worker)
        await session.flush()

    run = (
        await session.execute(
            select(WorkflowRun).where(
                WorkflowRun.workspace_id == workspace.id,
                WorkflowRun.idempotency_key == "seed-demo-run-1",
            )
        )
    ).scalar_one_or_none()

    if run is None:
        now = utc_now()
        run = WorkflowRun(
            workspace_id=workspace.id,
            workflow_id=workflow.id,
            workflow_version_id=version.id,
            trigger_type=TriggerType.MANUAL,
            idempotency_key="seed-demo-run-1",
            state=WorkflowRunState.SUCCEEDED,
            last_event_seq=0,
            started_at=now - timedelta(seconds=12),
            finished_at=now,
            created_by_user_id=operator_user.id,
        )
        session.add(run)
        await session.flush()

        for task_def in version.task_definitions:
            task_run = TaskRun(
                workspace_id=workspace.id,
                workflow_run_id=run.id,
                task_definition_id=task_def.id,
                node_key=task_def.node_key,
                execution_key=f"{run.id}:{task_def.node_key}",
                state=TaskRunState.SUCCEEDED,
                priority=task_def.priority,
                attempt_count=1,
                max_attempts=task_def.max_attempts,
                timeout_seconds=task_def.timeout_seconds,
                result_payload={"status": "ok", "seeded": True},
                started_at=now - timedelta(seconds=10),
                finished_at=now - timedelta(seconds=1),
            )
            session.add(task_run)
            await session.flush()
            session.add(
                TaskAttempt(
                    task_run_id=task_run.id,
                    worker_instance_id=worker.id,
                    attempt_number=1,
                    fence_token=uuid.uuid4(),
                    outcome=TaskAttemptOutcome.SUCCEEDED,
                    lease_expires_at=now + timedelta(minutes=5),
                    started_at=now - timedelta(seconds=10),
                    finished_at=now - timedelta(seconds=1),
                    result_payload={"status": "ok"},
                )
            )

        session.add(
            AuditLog(
                workspace_id=workspace.id,
                actor_user_id=admin_user.id,
                action="seed_demo_initialized",
                resource_type="workflow",
                resource_id=workflow.id,
                details={"workflow_name": workflow.name, "version_number": version.version_number},
            )
        )

    return {
        "workspace_id": str(workspace.id),
        "workflow_id": str(workflow.id),
        "workflow_version_id": str(version.id),
        "workflow_run_id": str(run.id),
    }


async def _main() -> None:
    db = DatabaseManager(get_settings())
    try:
        async with db.transaction() as session:
            result = await seed_demo_data(session)
        print(f"Seeded TaskFlowX demo data: {result}")
    finally:
        await db.dispose()


if __name__ == "__main__":
    asyncio.run(_main(), loop_factory=create_event_loop)
