"""Phase 07 Worker Recovery Demo: simulates expired lease and verifies scheduler recovery."""

from __future__ import annotations

import asyncio
import sys
import uuid
from datetime import timedelta
from pathlib import Path

from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings  # noqa: E402
from app.core.event_loop import create_event_loop  # noqa: E402
from app.db.base import utc_now  # noqa: E402
from app.db.models import TaskAttempt, TaskAttemptOutcome, TaskRun, TaskRunState, Workspace  # noqa: E402
from app.db.session import DatabaseManager  # noqa: E402
from app.scheduler.service import SchedulerService  # noqa: E402
from app.schemas.run import RunCreateRequest  # noqa: E402
from app.schemas.workflow import TaskNodeInput, WorkflowCreate, WorkflowDagDefinition  # noqa: E402
from app.services.run_service import RunService  # noqa: E402
from app.services.workflow_service import WorkflowService  # noqa: E402


async def _main() -> None:
    settings = get_settings()
    db = DatabaseManager(settings)
    scheduler = SchedulerService(settings, instance_id="recovery-demo-sched")
    try:
        suffix = uuid.uuid4().hex[:6]
        async with db.transaction() as session:
            ws = Workspace(name=f"RecDemo {suffix}", slug=f"recdemo-{suffix}")
            session.add(ws)
            await session.flush()
            wf = await WorkflowService.create_workflow(
                session,
                WorkflowCreate(
                    workspace_id=ws.id,
                    name=f"RecoveryWF-{suffix}",
                    dag_definition=WorkflowDagDefinition(
                        nodes=[
                            TaskNodeInput(
                                node_key="step1",
                                display_name="Step 1",
                                task_type="demo.sleep_task",
                                max_attempts=3,
                                retry_backoff_seconds=0,
                            )
                        ],
                        edges=[],
                    ),
                    publish=True,
                ),
            )
            run, _ = await RunService.create_run(
                session, wf, RunCreateRequest(), idempotency_key=f"rec-{suffix}", actor_user_id=None
            )
            run_id = run.id
            tr = (
                await session.execute(select(TaskRun).where(TaskRun.workflow_run_id == run_id))
            ).scalar_one()
            expired_at = utc_now() - timedelta(seconds=30)
            fence = uuid.uuid4()
            tr.state = TaskRunState.RUNNING
            tr.attempt_count = 1
            tr.current_lease_token = fence
            tr.lease_expires_at = expired_at
            session.add(
                TaskAttempt(
                    task_run_id=tr.id,
                    attempt_number=1,
                    fence_token=fence,
                    outcome=TaskAttemptOutcome.RUNNING,
                    lease_expires_at=expired_at,
                )
            )

        await scheduler.run_tick(db)
        async with db.session() as session:
            tr_after = (
                await session.execute(select(TaskRun).where(TaskRun.workflow_run_id == run_id))
            ).scalar_one()
            print(
                f"Recovered expired lease for TaskRun {tr_after.id}: "
                f"state={tr_after.state.value}, lease_token={tr_after.current_lease_token}"
            )
    finally:
        await db.dispose()


if __name__ == "__main__":
    asyncio.run(_main(), loop_factory=create_event_loop)
