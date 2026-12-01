"""Real PostgreSQL + Redis + FastAPI WebSocket & Monitoring integration tests (Phase 08)."""

from __future__ import annotations

import asyncio
import json
import os
import socket
import subprocess
import sys
import uuid
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import httpx
import pytest
import uvicorn
import websockets
from pydantic import SecretStr
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import Settings
from app.db.session import DatabaseManager
from app.events.publisher import emit_lifecycle_event
from app.events.relay import EventRelayService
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
async def rt_env() -> tuple[Settings, str]:
    base = Settings()
    base_url = base.database_url.get_secret_value()
    temp_db = f"taskflowx_p8_{uuid.uuid4().hex[:10]}"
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

    redis_client = Redis.from_url(base.redis_url.get_secret_value())
    keys = [k async for k in redis_client.scan_iter("rl:*")]
    if keys:
        await redis_client.delete(*keys)
    await redis_client.aclose()

    settings = Settings(
        database_url=SecretStr(target_url),
        rabbitmq_url=base.rabbitmq_url,
        redis_url=base.redis_url,
        jwt_secret_key=SecretStr("phase08-integration-test-jwt-secret-key-32bytes"),
        redis_channel_prefix=f"test_p8:{uuid.uuid4().hex[:6]}",
        auth_rate_limit_attempts=50,
    )
    try:
        yield settings, target_url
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


async def test_event_relay_ordering_redis_outage_and_recovery(
    rt_env: tuple[Settings, str],
) -> None:
    settings, _ = rt_env
    db = DatabaseManager(settings)
    redis = Redis.from_url(settings.redis_url.get_secret_value())
    relay = EventRelayService(settings, instance_id="p8-relay-1")

    run_id = uuid.uuid4()
    try:
        async with db.transaction() as session:
            e1 = await emit_lifecycle_event(
                session,
                event_type="workflow.started",
                stream_key=f"run:{run_id}",
                workflow_run_id=run_id,
                payload={"step": 1},
            )
            e2 = await emit_lifecycle_event(
                session,
                event_type="task.queued",
                stream_key=f"run:{run_id}",
                workflow_run_id=run_id,
                payload={"step": 2},
            )
            assert (e1.sequence, e2.sequence) == (1, 2)

        # Simulate Redis outage -> events stay PENDING for retry without crashing
        outage_res = await relay.run_tick(db, None)
        assert outage_res.failed == 2
        assert outage_res.published == 0

        # Subscribe & recover once Redis is back
        pubsub = redis.pubsub()
        channel = f"{settings.redis_channel_prefix}:run:{run_id}"
        await pubsub.subscribe(channel)

        # Reset available_at to now for immediate retry test
        async with db.transaction() as session:
            await session.execute(text("UPDATE execution_events SET available_at = now()"))

        ok_res = await relay.run_tick(db, redis)
        assert ok_res.published == 2

        received = []
        for _ in range(10):
            msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=0.5)
            if msg is not None:
                received.append(json.loads(msg["data"]))
                if len(received) == 2:
                    break
        await pubsub.aclose()
        assert [r["sequence"] for r in received] == [1, 2]
    finally:
        await redis.aclose()
        await db.dispose()


async def test_monitoring_rest_replay_snapshot_metrics_and_websocket_isolation(
    rt_env: tuple[Settings, str],
) -> None:
    settings, _ = rt_env
    app = create_app(settings=settings)

    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            # Register owner & outsider
            r1 = await client.post(
                "/api/v1/auth/register",
                json={
                    "email": "p8owner@taskflowx.local",
                    "username": "p8owner",
                    "full_name": "P8 Owner",
                    "password": "StrongPassword123!",
                },
            )
            owner_tok = r1.json()["access_token"]
            owner_hdr = {"Authorization": f"Bearer {owner_tok}"}

            r2 = await client.post(
                "/api/v1/auth/register",
                json={
                    "email": "p8outsider@taskflowx.local",
                    "username": "p8outsider",
                    "full_name": "P8 Outsider",
                    "password": "StrongPassword123!",
                },
            )
            outsider_hdr = {"Authorization": f"Bearer {r2.json()['access_token']}"}

            ws_res = await client.post(
                "/api/v1/workspaces",
                headers=owner_hdr,
                json={"name": "Obs WS", "slug": "obs-ws"},
            )
            ws_id = ws_res.json()["id"]

            wf_res = await client.post(
                f"/api/v1/workspaces/{ws_id}/workflows",
                headers=owner_hdr,
                json={
                    "name": "Obs WF",
                    "publish": True,
                    "dag_definition": {
                        "nodes": [
                            {"node_key": "n1", "display_name": "N1", "task_type": "demo.noop"}
                        ],
                        "edges": [],
                    },
                },
            )
            wf_id = wf_res.json()["id"]

            run_res = await client.post(
                f"/api/v1/workflows/{wf_id}/runs",
                headers={**owner_hdr, "Idempotency-Key": "obs-run-1"},
                json={"trigger_payload": {}},
            )
            run_id = run_res.json()["id"]

            # Snapshot & Event replay endpoints
            snap = await client.get(f"/api/v1/runs/{run_id}/snapshot", headers=owner_hdr)
            assert snap.status_code == 200
            assert snap.json()["last_event_seq"] >= 1

            replay = await client.get(
                f"/api/v1/runs/{run_id}/events?after_seq=0", headers=owner_hdr
            )
            assert replay.status_code == 200
            assert len(replay.json()["events"]) >= 1
            assert replay.json()["events"][0]["event_type"] == "workflow.started"

            # Monitoring REST endpoints + cross-workspace isolation
            assert (
                await client.get(f"/api/v1/monitoring/workspaces/{ws_id}", headers=owner_hdr)
            ).status_code == 200
            assert (
                await client.get(f"/api/v1/monitoring/workspaces/{ws_id}", headers=outsider_hdr)
            ).status_code == 403
            assert (
                await client.get("/api/v1/monitoring/workers", headers=outsider_hdr)
            ).status_code == 403
            assert (
                await client.get("/api/v1/monitoring/workers", headers=owner_hdr)
            ).status_code == 200
            assert (
                await client.get("/api/v1/monitoring/queues", headers=owner_hdr)
            ).status_code == 200
            assert (
                await client.get("/api/v1/monitoring/scheduler", headers=owner_hdr)
            ).status_code == 200
            assert (
                await client.get("/api/v1/monitoring/dispatcher", headers=owner_hdr)
            ).status_code == 200

            # Prometheus /metrics endpoint
            metrics_res = await client.get("/metrics")
            assert metrics_res.status_code == 200
            assert "taskflowx_api_http_requests_total" in metrics_res.text

            # Cross-workspace WebSocket ticket denied
            bad_tkt = await client.post(
                "/api/v1/ws/tickets",
                headers=outsider_hdr,
                json={"scope": "run", "resource_id": run_id},
            )
            assert bad_tkt.status_code == 403

            # Valid WebSocket ticket minted for owner
            good_tkt = await client.post(
                "/api/v1/ws/tickets",
                headers=owner_hdr,
                json={"scope": "run", "resource_id": run_id},
            )
            assert good_tkt.status_code == 201
            ticket_val = good_tkt.json()["ticket"]

    # Exercise real WebSocket connection & replay via in-process uvicorn + websockets
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]

    uv_config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(uv_config)
    srv_task = asyncio.create_task(server.serve())
    try:
        for _ in range(40):
            if server.started:
                break
            await asyncio.sleep(0.05)
        async with websockets.connect(
            f"ws://127.0.0.1:{port}/api/v1/ws/runs/{run_id}?ticket={ticket_val}&after_seq=0"
        ) as ws:
            raw_msg = await asyncio.wait_for(ws.recv(), timeout=5.0)
            msg_json = json.loads(raw_msg)
            assert msg_json["event_type"] == "workflow.started"
            assert msg_json["sequence"] == 1
    finally:
        server.should_exit = True
        await srv_task
