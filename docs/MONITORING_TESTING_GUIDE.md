# TaskFlowX Monitoring Testing Guide

This guide covers unit, real integration, and live Docker verification for Phase 08 real-time monitoring, WebSockets, replay, and metrics.

## Automated Test Suite

- **Unit tests**: `backend/tests/unit/test_phase08_monitoring_and_events.py` (redaction, schemas, `channels_for_event`, slow-client backpressure, ticket store).
- **Integration tests**: `backend/tests/integration/test_phase08_realtime.py` (real PostgreSQL `execution_events`, Redis Pub/Sub relay, `uvicorn` + `websockets` handshake, `after_seq` replay, cross-workspace isolation, `/metrics`).

```powershell
# Run full test suite with integration tests enabled against Docker Compose infra
$env:TASKFLOWX_INTEGRATION="1"
$env:TASKFLOWX_DATABASE_URL="postgresql+psycopg://taskflowx:taskflowx-dev-password@127.0.0.1:5432/taskflowx"
$env:TASKFLOWX_RABBITMQ_URL="amqp://taskflowx:taskflowx-dev-password@127.0.0.1:5672//"
$env:TASKFLOWX_REDIS_URL="redis://127.0.0.1:6379/0"
cd backend
uv run --locked ruff check . ..\scripts
uv run --locked ruff format --check . ..\scripts
uv run --locked mypy app
uv run --locked pytest -v
```

## Live Docker Demo Scripts

```powershell
cd backend
uv run --locked python ..\scripts\demo_realtime_monitoring.py
uv run --locked python ..\scripts\demo_websocket_reconnect.py
uv run --locked python ..\scripts\demo_event_replay.py
uv run --locked python ..\scripts\demo_metrics.py
```
