"""Integration tests for Phase 09 minimal backend API extensions."""

from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import create_app


@pytest.mark.asyncio
async def test_phase09_api_extensions_and_rbac() -> None:
    app = create_app()
    suffix = uuid.uuid4().hex[:8]
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
    ):
        owner_reg = await client.post(
            "/api/v1/auth/register",
            json={
                "email": f"p9owner-{suffix}@taskflowx.local",
                "username": f"p9owner_{suffix}",
                "full_name": "P9 Owner",
                "password": "DemoPassword123!",
            },
        )
        assert owner_reg.status_code == 201
        owner_headers = {"Authorization": f"Bearer {owner_reg.json()['access_token']}"}

        viewer_reg = await client.post(
            "/api/v1/auth/register",
            json={
                "email": f"p9viewer-{suffix}@taskflowx.local",
                "username": f"p9viewer_{suffix}",
                "full_name": "P9 Viewer",
                "password": "DemoPassword123!",
            },
        )
        assert viewer_reg.status_code == 201
        viewer_headers = {"Authorization": f"Bearer {viewer_reg.json()['access_token']}"}

        # 1. Task registry metadata endpoint
        tt_resp = await client.get("/api/v1/task-types", headers=owner_headers)
        assert tt_resp.status_code == 200
        task_types = tt_resp.json()
        assert any(t["task_type"] == "demo.generate_records" for t in task_types)
        gen = next(t for t in task_types if t["task_type"] == "demo.generate_records")
        assert "properties" in gen["input_schema"]
        assert "properties" in gen["output_schema"]

        # 2. Workspace + viewer membership
        ws_resp = await client.post(
            "/api/v1/workspaces",
            json={"name": f"P9 WS {suffix}", "slug": f"p9-ws-{suffix}"},
            headers=owner_headers,
        )
        assert ws_resp.status_code == 201
        ws_id = ws_resp.json()["id"]

        add_viewer = await client.post(
            f"/api/v1/workspaces/{ws_id}/members",
            json={"email": f"p9viewer-{suffix}@taskflowx.local", "role_name": "viewer"},
            headers=owner_headers,
        )
        assert add_viewer.status_code == 201

        # 3. Workflow with node position persistence
        wf_resp = await client.post(
            f"/api/v1/workspaces/{ws_id}/workflows",
            json={
                "name": f"P9 Workflow {suffix}",
                "publish": True,
                "dag_definition": {
                    "nodes": [
                        {
                            "node_key": "step_one",
                            "display_name": "Step One",
                            "task_type": "demo.echo",
                            "position": {"x": 120.5, "y": 240.0},
                        }
                    ],
                    "edges": [],
                },
            },
            headers=owner_headers,
        )
        assert wf_resp.status_code == 201
        wf = wf_resp.json()
        assert wf["draft_definition"]["nodes"][0]["position"] == {"x": 120.5, "y": 240.0}

        # 4. Run + workspace runs + attempts
        run_resp = await client.post(
            f"/api/v1/workflows/{wf['id']}/runs",
            json={"trigger_payload": {"source": "test"}},
            headers=owner_headers,
        )
        assert run_resp.status_code == 201
        run_id = run_resp.json()["id"]

        ws_runs = await client.get(f"/api/v1/workspaces/{ws_id}/runs", headers=viewer_headers)
        assert ws_runs.status_code == 200
        assert any(r["id"] == run_id for r in ws_runs.json())

        attempts_resp = await client.get(f"/api/v1/runs/{run_id}/attempts", headers=viewer_headers)
        assert attempts_resp.status_code == 200
        assert isinstance(attempts_resp.json(), list)

        # 5. Workspace schedules
        sched_resp = await client.post(
            f"/api/v1/workflows/{wf['id']}/schedules",
            json={"name": "P9 Schedule", "cron_expression": "*/15 * * * *", "timezone": "UTC"},
            headers=owner_headers,
        )
        assert sched_resp.status_code == 201
        ws_scheds = await client.get(
            f"/api/v1/workspaces/{ws_id}/schedules", headers=viewer_headers
        )
        assert ws_scheds.status_code == 200
        assert len(ws_scheds.json()) == 1

        # 6. Audit logs RBAC: owner allowed, viewer forbidden
        audit_ok = await client.get(f"/api/v1/workspaces/{ws_id}/audit-logs", headers=owner_headers)
        assert audit_ok.status_code == 200
        assert len(audit_ok.json()) >= 1

        audit_denied = await client.get(
            f"/api/v1/workspaces/{ws_id}/audit-logs", headers=viewer_headers
        )
        assert audit_denied.status_code == 403
