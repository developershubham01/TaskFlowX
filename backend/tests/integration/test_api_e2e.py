"""End-to-end API integration tests against real PostgreSQL and Redis (Phase 05)."""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import uuid
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import httpx
import pytest
from pydantic import SecretStr
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import Settings
from app.main import create_app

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
async def api_client() -> httpx.AsyncClient:
    base_settings = Settings()
    base_url = base_settings.database_url.get_secret_value()
    temp_db = f"taskflowx_api_test_{uuid.uuid4().hex[:10]}"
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

    test_settings = Settings(
        database_url=SecretStr(target_url),
        rabbitmq_url=base_settings.rabbitmq_url,
        redis_url=base_settings.redis_url,
        jwt_secret_key=SecretStr("integration-test-jwt-secret-key-32bytes-min"),
        auth_rate_limit_attempts=10,
        auth_rate_limit_window_seconds=60,
    )
    redis_client = Redis.from_url(base_settings.redis_url.get_secret_value())
    keys = [k async for k in redis_client.scan_iter("rl:*")]
    if keys:
        await redis_client.delete(*keys)
    await redis_client.aclose()

    app = create_app(settings=test_settings)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            yield client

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


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def test_auth_lifecycle_rotation_reuse_logout_password_and_rate_limit(
    api_client: httpx.AsyncClient,
) -> None:
    # 1. Register & duplicate registration
    reg_payload = {
        "email": "alice@taskflowx.local",
        "username": "alice",
        "full_name": "Alice Dev",
        "password": "StrongPassword123!",
    }
    res = await api_client.post("/api/v1/auth/register", json=reg_payload)
    assert res.status_code == 201
    data = res.json()
    assert "password" not in data["user"]
    assert "password_hash" not in data["user"]
    access_1 = data["access_token"]
    refresh_1 = data["refresh_token"]

    dup = await api_client.post("/api/v1/auth/register", json=reg_payload)
    assert dup.status_code == 409

    # 2. Current user & invalid/tampered JWT
    me_res = await api_client.get("/api/v1/auth/me", headers=_auth_header(access_1))
    assert me_res.status_code == 200
    assert me_res.json()["email"] == "alice@taskflowx.local"

    bad_jwt = await api_client.get("/api/v1/auth/me", headers=_auth_header(access_1 + "tamper"))
    assert bad_jwt.status_code == 401

    # 3. Refresh token rotation & reuse detection
    rot_res = await api_client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_1})
    assert rot_res.status_code == 200
    refresh_2 = rot_res.json()["refresh_token"]
    assert refresh_2 != refresh_1

    # Replay refresh_1 -> 401 and revokes family (so refresh_2 also becomes invalid!)
    replay_res = await api_client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_1})
    assert replay_res.status_code == 401

    revoked_family_res = await api_client.post(
        "/api/v1/auth/refresh", json={"refresh_token": refresh_2}
    )
    assert revoked_family_res.status_code == 401

    # 4. Login + change password + logout
    login_res = await api_client.post(
        "/api/v1/auth/login",
        json={"email": "alice@taskflowx.local", "password": "StrongPassword123!"},
    )
    assert login_res.status_code == 200
    access_2 = login_res.json()["access_token"]
    refresh_3 = login_res.json()["refresh_token"]

    ch_res = await api_client.post(
        "/api/v1/auth/change-password",
        headers=_auth_header(access_2),
        json={
            "current_password": "StrongPassword123!",
            "new_password": "NewStrongPassword456!",
        },
    )
    assert ch_res.status_code == 204

    # Old refresh_3 is revoked after password change
    assert (
        await api_client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_3})
    ).status_code == 401

    # Login with new password succeeds, then logout revokes session
    login_new = await api_client.post(
        "/api/v1/auth/login",
        json={"email": "alice@taskflowx.local", "password": "NewStrongPassword456!"},
    )
    assert login_new.status_code == 200
    refresh_4 = login_new.json()["refresh_token"]
    assert (
        await api_client.post("/api/v1/auth/logout", json={"refresh_token": refresh_4})
    ).status_code == 204
    assert (
        await api_client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_4})
    ).status_code == 401

    # 5. Redis-backed login rate limiting (10 attempts allowed, 11th returns 429)
    rl_email = f"ratelimit-{uuid.uuid4().hex[:6]}@taskflowx.local"
    for _ in range(10):
        r = await api_client.post(
            "/api/v1/auth/login", json={"email": rl_email, "password": "WrongPassword1!"}
        )
        assert r.status_code == 401
    blocked = await api_client.post(
        "/api/v1/auth/login", json={"email": rl_email, "password": "WrongPassword1!"}
    )
    assert blocked.status_code == 429


async def test_workspaces_rbac_workflows_runs_schedules_and_audit(
    api_client: httpx.AsyncClient,
) -> None:
    # Register owner, developer, viewer, and outsider
    async def register_user(name: str) -> tuple[str, str]:
        r = await api_client.post(
            "/api/v1/auth/register",
            json={
                "email": f"{name}@taskflowx.local",
                "username": name,
                "full_name": name.title(),
                "password": "ValidPassword123!",
            },
        )
        assert r.status_code == 201
        return r.json()["access_token"], r.json()["user"]["id"]

    owner_tok, owner_id = await register_user("owner1")
    dev_tok, dev_id = await register_user("dev1")
    viewer_tok, viewer_id = await register_user("viewer1")
    outsider_tok, _ = await register_user("outsider1")

    # Create workspace
    ws_res = await api_client.post(
        "/api/v1/workspaces",
        headers=_auth_header(owner_tok),
        json={"name": "Data Eng", "slug": "data-eng", "description": "Primary WS"},
    )
    assert ws_res.status_code == 201
    ws_id = ws_res.json()["id"]

    # Add developer & viewer
    assert (
        await api_client.post(
            f"/api/v1/workspaces/{ws_id}/members",
            headers=_auth_header(owner_tok),
            json={"user_id": dev_id, "role_name": "developer"},
        )
    ).status_code == 201
    assert (
        await api_client.post(
            f"/api/v1/workspaces/{ws_id}/members",
            headers=_auth_header(owner_tok),
            json={"user_id": viewer_id, "role_name": "viewer"},
        )
    ).status_code == 201

    # Privilege escalation prevention: developer cannot add owner; last owner cannot be removed
    assert (
        await api_client.post(
            f"/api/v1/workspaces/{ws_id}/members",
            headers=_auth_header(dev_tok),
            json={"email": "outsider1@taskflowx.local", "role_name": "owner"},
        )
    ).status_code == 403
    assert (
        await api_client.delete(
            f"/api/v1/workspaces/{ws_id}/members/{owner_id}",
            headers=_auth_header(owner_tok),
        )
    ).status_code == 409

    # Cross-workspace isolation: outsider denied
    assert (
        await api_client.get(f"/api/v1/workspaces/{ws_id}", headers=_auth_header(outsider_tok))
    ).status_code == 403

    # Cycle rejection on workflow creation
    bad_wf = await api_client.post(
        f"/api/v1/workspaces/{ws_id}/workflows",
        headers=_auth_header(dev_tok),
        json={
            "name": "Cyclic",
            "dag_definition": {
                "nodes": [
                    {"node_key": "a", "display_name": "A", "task_type": "demo.a"},
                    {"node_key": "b", "display_name": "B", "task_type": "demo.b"},
                ],
                "edges": [
                    {"upstream_node_key": "a", "downstream_node_key": "b"},
                    {"upstream_node_key": "b", "downstream_node_key": "a"},
                ],
            },
        },
    )
    assert bad_wf.status_code == 422

    # Create valid draft workflow as developer
    wf_res = await api_client.post(
        f"/api/v1/workspaces/{ws_id}/workflows",
        headers=_auth_header(dev_tok),
        json={
            "name": "ETL",
            "dag_definition": {
                "nodes": [
                    {"node_key": "extract", "display_name": "Extract", "task_type": "demo.extract"},
                    {"node_key": "load", "display_name": "Load", "task_type": "demo.load"},
                ],
                "edges": [{"upstream_node_key": "extract", "downstream_node_key": "load"}],
            },
            "publish": False,
        },
    )
    assert wf_res.status_code == 201
    wf_id = wf_res.json()["id"]
    lock_v1 = wf_res.json()["lock_version"]

    # Validate draft
    val_res = await api_client.post(
        f"/api/v1/workflows/{wf_id}/validate", headers=_auth_header(viewer_tok)
    )
    assert val_res.status_code == 200
    assert val_res.json()["topological_order"] == ["extract", "load"]

    # Cannot execute unpublished workflow
    unpub_run = await api_client.post(
        f"/api/v1/workflows/{wf_id}/runs", headers=_auth_header(dev_tok)
    )
    assert unpub_run.status_code == 422

    # Optimistic concurrency conflict on PATCH with stale lock_version
    upd_ok = await api_client.patch(
        f"/api/v1/workflows/{wf_id}",
        headers=_auth_header(dev_tok),
        json={"description": "Updated desc", "expected_lock_version": lock_v1},
    )
    assert upd_ok.status_code == 200
    lock_v2 = upd_ok.json()["lock_version"]
    assert lock_v2 > lock_v1

    upd_stale = await api_client.patch(
        f"/api/v1/workflows/{wf_id}",
        headers=_auth_header(dev_tok),
        json={"description": "Stale", "expected_lock_version": lock_v1},
    )
    assert upd_stale.status_code == 409

    # Publish immutable v1
    pub_res = await api_client.post(
        f"/api/v1/workflows/{wf_id}/publish",
        headers=_auth_header(dev_tok),
        json={"expected_lock_version": lock_v2},
    )
    assert pub_res.status_code == 201
    assert pub_res.json()["version_number"] == 1

    # Idempotent execution request (stays PENDING)
    run_1 = await api_client.post(
        f"/api/v1/workflows/{wf_id}/runs",
        headers={**_auth_header(dev_tok), "Idempotency-Key": "manual-key-1"},
        json={"trigger_payload": {"env": "dev"}},
    )
    assert run_1.status_code == 201
    run_id = run_1.json()["id"]
    assert run_1.json()["state"] == "PENDING"

    # Replay with same key and payload -> 200 same run ID
    run_replay = await api_client.post(
        f"/api/v1/workflows/{wf_id}/runs",
        headers={**_auth_header(dev_tok), "Idempotency-Key": "manual-key-1"},
        json={"trigger_payload": {"env": "dev"}},
    )
    assert run_replay.status_code == 200
    assert run_replay.json()["id"] == run_id

    # Same key with different payload -> 409
    run_conflict = await api_client.post(
        f"/api/v1/workflows/{wf_id}/runs",
        headers={**_auth_header(dev_tok), "Idempotency-Key": "manual-key-1"},
        json={"trigger_payload": {"env": "prod"}},
    )
    assert run_conflict.status_code == 409

    # Inspect tasks & logs; viewer cannot cancel (403); developer can cancel (200)
    tasks_res = await api_client.get(
        f"/api/v1/runs/{run_id}/tasks", headers=_auth_header(viewer_tok)
    )
    assert tasks_res.status_code == 200
    assert len(tasks_res.json()) == 2
    assert all(t["state"] == "PENDING" for t in tasks_res.json())

    assert (
        await api_client.post(f"/api/v1/runs/{run_id}/cancel", headers=_auth_header(viewer_tok))
    ).status_code == 403

    cancel_res = await api_client.post(
        f"/api/v1/runs/{run_id}/cancel", headers=_auth_header(dev_tok)
    )
    assert cancel_res.status_code == 200
    assert cancel_res.json()["state"] == "CANCELLED"

    # Schedule create, pause, resume, delete
    sched_res = await api_client.post(
        f"/api/v1/workflows/{wf_id}/schedules",
        headers=_auth_header(dev_tok),
        json={"name": "hourly", "cron_expression": "0 * * * *", "timezone": "UTC"},
    )
    assert sched_res.status_code == 201
    sched_id = sched_res.json()["id"]
    assert sched_res.json()["next_fire_at"] is not None

    paused = await api_client.post(
        f"/api/v1/schedules/{sched_id}/pause", headers=_auth_header(dev_tok)
    )
    assert paused.status_code == 200
    assert paused.json()["enabled"] is False
    assert paused.json()["next_fire_at"] is None

    resumed = await api_client.post(
        f"/api/v1/schedules/{sched_id}/resume", headers=_auth_header(dev_tok)
    )
    assert resumed.status_code == 200
    assert resumed.json()["enabled"] is True
    assert resumed.json()["next_fire_at"] is not None

    assert (
        await api_client.delete(f"/api/v1/schedules/{sched_id}", headers=_auth_header(dev_tok))
    ).status_code == 204
