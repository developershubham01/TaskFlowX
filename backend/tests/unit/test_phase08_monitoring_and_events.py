"""Unit tests for Phase 08 redaction, schemas, WS tickets, metrics, and configs."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path

import yaml

from app.api.ws import WsConnectionManager, WsTicketStore
from app.core.metrics import ApiMetrics
from app.core.redaction import redact_text, sanitize_payload
from app.events.relay import channels_for_event
from app.events.schemas import LifecycleEventMessage

ROOT = Path(__file__).resolve().parents[3]


def test_secret_redaction_and_payload_bounding() -> None:
    raw = (
        "Connecting to postgresql+psycopg://taskflowx:supersecret@postgres:5432/taskflowx "
        "with Bearer abc.def.ghi"
    )
    redacted = redact_text(raw)
    assert "supersecret" not in redacted
    assert "abc.def.ghi" not in redacted
    assert "[REDACTED]" in redacted

    payload = sanitize_payload(
        {
            "password": "p1",
            "jwt_token": "t1",
            "nested": {"dsn": "redis://:pass@redis:6379/0", "safe": "ok"},
            "long": "x" * 1000,
        }
    )
    assert payload["password"] == "[REDACTED]"
    assert payload["jwt_token"] == "[REDACTED]"
    assert payload["nested"]["dsn"] == "[REDACTED]"
    assert payload["nested"]["safe"] == "ok"
    assert len(payload["long"]) <= 500


def test_lifecycle_event_channels() -> None:
    ws_id = uuid.uuid4()
    run_id = uuid.uuid4()
    ev = LifecycleEventMessage(
        id=uuid.uuid4(),
        event_type="task.started",
        stream_key=f"run:{run_id}",
        sequence=1,
        workspace_id=ws_id,
        workflow_run_id=run_id,
        payload={"node_key": "a"},
        created_at=datetime.now(UTC),
    )
    chans = channels_for_event("taskflowx:events", ev)
    assert f"taskflowx:events:workspace:{ws_id}" in chans
    assert f"taskflowx:events:run:{run_id}" in chans


async def test_ws_ticket_single_use_and_backpressure() -> None:
    store = WsTicketStore(redis=None, ttl_seconds=30)
    ticket = await store.mint({"user_id": "u1", "scope": "run", "resource_id": "r1"})
    first = await store.consume(ticket)
    assert first is not None and first["user_id"] == "u1"
    second = await store.consume(ticket)
    assert second is None  # Single-use enforced

    metrics = ApiMetrics()
    mgr = WsConnectionManager(max_connections=2, queue_maxsize=2, metrics=metrics)

    class _FakeWS:
        pass

    ws1 = _FakeWS()
    mgr.register(ws1, "run")  # type: ignore[arg-type]
    assert mgr.enqueue_nonblocking(ws1, "m1") is True  # type: ignore[arg-type]
    assert mgr.enqueue_nonblocking(ws1, "m2") is True  # type: ignore[arg-type]
    assert mgr.enqueue_nonblocking(ws1, "m3") is False  # type: ignore[arg-type]  # Slow client dropped!
    mgr.unregister(ws1, "slow")  # type: ignore[arg-type]


def test_prometheus_metrics_and_grafana_configs_valid() -> None:
    metrics = ApiMetrics()
    metrics.http_requests_total.labels(method="GET", status_code="200").inc()
    rendered = metrics.render().decode("utf-8")
    assert "taskflowx_api_http_requests_total" in rendered

    prom_cfg = yaml.safe_load(
        (ROOT / "infrastructure" / "prometheus" / "prometheus.yml").read_text()
    )
    jobs = {j["job_name"] for j in prom_cfg["scrape_configs"]}
    assert {
        "taskflowx-api",
        "taskflowx-scheduler",
        "taskflowx-dispatcher",
        "taskflowx-worker",
        "taskflowx-event-relay",
        "postgres-exporter",
        "redis-exporter",
        "rabbitmq",
    }.issubset(jobs)

    alerts = yaml.safe_load((ROOT / "infrastructure" / "prometheus" / "alerts.yml").read_text())
    rule_count = sum(len(g["rules"]) for g in alerts["groups"])
    assert rule_count >= 14

    dash_dir = ROOT / "infrastructure" / "grafana" / "provisioning" / "dashboards" / "json"
    dash_files = list(dash_dir.glob("*.json"))
    assert len(dash_files) == 6
    for df in dash_files:
        parsed = json.loads(df.read_text(encoding="utf-8"))
        assert "panels" in parsed and len(parsed["panels"]) >= 4
