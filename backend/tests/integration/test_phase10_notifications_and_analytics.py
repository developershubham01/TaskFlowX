"""Phase 10 integration tests for durable notifications and >200-run historical analytics."""

from __future__ import annotations

import os
import uuid
from datetime import timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.core.config import get_settings
from app.db.base import utc_now
from app.db.models import (
    TaskDefinition,
    TaskPriority,
    TaskRun,
    TaskRunState,
    TriggerType,
    Workflow,
    WorkflowRun,
    WorkflowRunState,
    WorkflowVersion,
)
from app.db.session import DatabaseManager
from app.events.publisher import emit_lifecycle_event
from app.main import create_app

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.getenv("TASKFLOWX_INTEGRATION") != "1",
        reason="Set TASKFLOWX_INTEGRATION=1 to run PostgreSQL/Redis integration tests",
    ),
]


async def _register_and_login(
    client: AsyncClient, email: str, username: str, password: str = "Phase10TestPass123!"
) -> tuple[str, str]:
    res = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "username": username,
            "full_name": username,
            "password": password,
        },
    )
    assert res.status_code == 201, res.text
    token = res.json()["access_token"]
    slug_suffix = uuid.uuid4().hex[:8]
    ws_res = await client.post(
        "/api/v1/workspaces",
        json={"name": f"WS {slug_suffix}", "slug": f"ws-{slug_suffix}"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert ws_res.status_code == 201, ws_res.text
    ws_id = ws_res.json()["id"]
    return token, ws_id


async def test_persistent_notifications_and_cross_user_isolation() -> None:
    cfg = get_settings().model_copy(update={"auth_rate_limit_attempts": 1000})
    app = create_app(settings=cfg)
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            suffix = uuid.uuid4().hex[:8]
            token_a, ws_a = await _register_and_login(
                client, f"notif-a-{suffix}@taskflowx.local", f"notif_a_{suffix}"
            )
            token_b, _ = await _register_and_login(
                client, f"notif-b-{suffix}@taskflowx.local", f"notif_b_{suffix}"
            )

            db = DatabaseManager(get_settings())
            try:
                async with db.session() as session:
                    ev = await emit_lifecycle_event(
                        session,
                        event_type="workflow.completed",
                        stream_key=f"workspace:{ws_a}",
                        workspace_id=uuid.UUID(ws_a),
                        workflow_run_id=uuid.uuid4(),
                        payload={"message": "Phase 10 durable notification"},
                    )
                    await session.commit()
                    assert ev.id is not None
            finally:
                await db.dispose()

            # User A sees the notification
            list_a = await client.get(
                "/api/v1/notifications",
                headers={"Authorization": f"Bearer {token_a}"},
            )
            assert list_a.status_code == 200
            items_a = list_a.json()
            assert len(items_a) >= 1
            notif_id = items_a[0]["id"]
            assert items_a[0]["is_read"] is False

            # User B cannot see or mark User A's notification
            list_b = await client.get(
                "/api/v1/notifications",
                headers={"Authorization": f"Bearer {token_b}"},
            )
            assert list_b.status_code == 200
            assert all(n["id"] != notif_id for n in list_b.json())

            cross_mark = await client.post(
                f"/api/v1/notifications/{notif_id}/read",
                headers={"Authorization": f"Bearer {token_b}"},
            )
            assert cross_mark.status_code == 404

            # User A marks as read, then verifies unread_only filter
            mark_a = await client.post(
                f"/api/v1/notifications/{notif_id}/read",
                headers={"Authorization": f"Bearer {token_a}"},
            )
            assert mark_a.status_code == 200
            assert mark_a.json()["is_read"] is True

            unread_a = await client.get(
                "/api/v1/notifications?unread_only=true",
                headers={"Authorization": f"Bearer {token_a}"},
            )
            assert unread_a.status_code == 200
            assert all(n["id"] != notif_id for n in unread_a.json())

            # Mark all read returns 0 when already read
            mark_all = await client.post(
                "/api/v1/notifications/read-all",
                headers={"Authorization": f"Bearer {token_a}"},
            )
            assert mark_all.status_code == 200
            assert mark_all.json()["updated"] == 0


async def test_historical_analytics_exceeds_200_run_cap_and_isolates_workspaces() -> None:
    cfg = get_settings().model_copy(update={"auth_rate_limit_attempts": 1000})
    app = create_app(settings=cfg)
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            suffix = uuid.uuid4().hex[:8]
            token_a, ws_a = await _register_and_login(
                client, f"ana-a-{suffix}@taskflowx.local", f"ana_a_{suffix}"
            )
            token_b, _ = await _register_and_login(
                client, f"ana-b-{suffix}@taskflowx.local", f"ana_b_{suffix}"
            )

            db = DatabaseManager(get_settings())
            try:
                async with db.session() as session:
                    user_id = (
                        await session.execute(
                            text("SELECT id FROM users WHERE email = :e"),
                            {"e": f"ana-a-{suffix}@taskflowx.local"},
                        )
                    ).scalar_one()
                    wf = Workflow(
                        workspace_id=uuid.UUID(ws_a),
                        name=f"Analytics WF {suffix}",
                        description="Seed >200 runs",
                        created_by_user_id=user_id,
                    )
                    session.add(wf)
                    await session.flush()

                    wv = WorkflowVersion(
                        workspace_id=uuid.UUID(ws_a),
                        workflow_id=wf.id,
                        version_number=1,
                        dag_definition={"nodes": [], "edges": []},
                        checksum=uuid.uuid4().hex,
                        created_by_user_id=user_id,
                    )
                    session.add(wv)
                    await session.flush()

                    td = TaskDefinition(
                        workspace_id=uuid.UUID(ws_a),
                        workflow_version_id=wv.id,
                        node_key="step_1",
                        display_name="Step 1",
                        task_type="demo.generate_records",
                    )
                    session.add(td)
                    await session.flush()

                    now = utc_now()
                    runs = []
                    for i in range(215):
                        state = (
                            WorkflowRunState.SUCCEEDED if i % 5 != 0 else WorkflowRunState.FAILED
                        )
                        started = now - timedelta(hours=(i % 48) + 1)
                        finished = started + timedelta(seconds=10 + (i % 5))
                        runs.append(
                            WorkflowRun(
                                workspace_id=uuid.UUID(ws_a),
                                workflow_id=wf.id,
                                workflow_version_id=wv.id,
                                state=state,
                                trigger_type=TriggerType.MANUAL,
                                started_at=started,
                                finished_at=finished,
                                created_at=started,
                            )
                        )
                    session.add_all(runs)
                    await session.flush()

                    # Add one retried task run
                    session.add(
                        TaskRun(
                            workspace_id=uuid.UUID(ws_a),
                            workflow_run_id=runs[0].id,
                            task_definition_id=td.id,
                            node_key="step_1",
                            execution_key=f"{runs[0].id}:step_1",
                            priority=TaskPriority.NORMAL,
                            state=TaskRunState.SUCCEEDED,
                            attempt_count=3,
                            created_at=now - timedelta(hours=2),
                        )
                    )
                    await session.commit()
            finally:
                await db.dispose()

            # Verify analytics aggregates all 215 runs (not capped at 200)
            res = await client.get(
                f"/api/v1/workspaces/{ws_a}/analytics?range=7d&granularity=day",
                headers={"Authorization": f"Bearer {token_a}"},
            )
            assert res.status_code == 200, res.text
            body = res.json()
            assert body["total_runs"] == 215
            assert body["succeeded"] == 172
            assert body["failed"] == 43
            assert body["total_retries"] == 2
            assert body["avg_duration_seconds"] is not None
            assert body["p50_duration_seconds"] is not None
            assert body["p95_duration_seconds"] is not None
            assert len(body["buckets"]) >= 1

            # Verify workspace isolation for non-member
            forbidden = await client.get(
                f"/api/v1/workspaces/{ws_a}/analytics?range=7d&granularity=day",
                headers={"Authorization": f"Bearer {token_b}"},
            )
            assert forbidden.status_code == 403
