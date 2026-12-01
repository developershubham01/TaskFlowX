# TaskFlowX Real-Time Event Architecture

TaskFlowX separates **durable event ordering** (PostgreSQL) from **low-latency fan-out** (Redis Pub/Sub + WebSockets). PostgreSQL is the source of truth for all workflow and task lifecycle events; Redis Pub/Sub is strictly a best-effort notification bus.

## Architecture Overview

```mermaid
flowchart LR
    API["FastAPI API\n(run_service / workflow_service)"] -->|TX: state + emit_lifecycle_event| PG[("PostgreSQL\nexecution_events + stream_cursors")]
    SCHED["Scheduler\n(app.scheduler.service)"] -->|TX: state + emit_lifecycle_event| PG
    WRK["Workers (x3)\n(app.worker.service)"] -->|TX: state + logs + emit_lifecycle_event| PG

    PG -->|Claim PENDING batch\nFOR UPDATE SKIP LOCKED| RELAY["event-relay\n(app.events.relay, :8004)"]
    RELAY -->|PUBLISH notifications| REDIS[("Redis Pub/Sub\ntaskflowx:events:*")]
    REDIS -->|Subscribe| WS["API WebSocket Manager\n(/api/v1/ws/*)"]
    PG -->|Replay after_seq > 0| WS
    WS -->|Single-use ticket + Origin check| CLIENT["Browser / CLI Clients"]
```

## Durable Event Tables

1. **`stream_cursors`** (`backend/app/db/models.py`):
   - `stream_key` (PK, `VARCHAR(180)`): e.g. `run:<uuid>`, `workspace:<uuid>`, `workers:global`.
   - `last_sequence` (`BIGINT`): atomically incremented via PostgreSQL `INSERT ... ON CONFLICT (stream_key) DO UPDATE SET last_sequence = stream_cursors.last_sequence + 1 RETURNING last_sequence`.
2. **`execution_events`** (`backend/app/db/models.py`):
   - `id` (`UUID` PK), `stream_key`, `sequence` (`BIGINT`), unique `(stream_key, sequence)`.
   - `event_type` (`VARCHAR(64)`): `workflow.queued`, `workflow.started`, `workflow.completed`, `workflow.failed`, `workflow.cancelled`, `task.queued`, `task.started`, `task.succeeded`, `task.retrying`, `task.failed`, `task.log`, `worker.heartbeat`, `worker.status`.
   - `workspace_id`, `workflow_run_id`, `task_run_id`, `payload` (`JSONB`, sanitized via `backend/app/core/redaction.py`), `created_at`.
   - Relay tracking: `relay_status` (`PENDING`, `PROCESSING`, `PUBLISHED`), `claimed_at`, `published_at`, `retry_count`, `last_error`.
   - Partial index `ix_execution_events_relay_pending` on `(created_at)` where `relay_status IN ('PENDING', 'PROCESSING')`.

## Transactional Guarantees

- Every state transition in `WorkflowService`, `RunService`, `SchedulerService`, and `WorkerService` calls `emit_lifecycle_event(...)` (`backend/app/events/publisher.py`) **inside the same database transaction** as the domain state update.
- If the transaction rolls back, no phantom event is recorded or published.
- Secrets, database URLs, and bearer tokens in payloads and log messages are redacted by `redact_text()` and `sanitize_payload()` before persistence.
