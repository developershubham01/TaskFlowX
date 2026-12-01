# TaskFlowX Redis Event Relay

`event-relay` (`backend/app/events/relay.py`) is an independent background service that bridges durable PostgreSQL `execution_events` to Redis Pub/Sub channels.

## How the Relay Works

```mermaid
flowchart TD
    POLL["Poll cycle (event_relay_poll_interval_seconds = 0.25s)"] --> CLAIM["UPDATE execution_events\nSET relay_status = 'PROCESSING', claimed_at = now()\nWHERE id IN (SELECT ... FOR UPDATE SKIP LOCKED)"]
    CLAIM --> RECLAIM["Also reclaim stale PROCESSING rows\nolder than event_relay_claim_timeout_seconds (30s)"]
    RECLAIM --> PUB["PUBLISH JSON frame to Redis channels:\n1. taskflowx:events:run:<run_id>\n2. taskflowx:events:workspace:<ws_id>\n3. taskflowx:events:run_logs:<run_id> (if task.log)\n4. taskflowx:events:workers (if worker.*)"]
    PUB -->|Success| MARK["UPDATE relay_status = 'PUBLISHED', published_at = now()"]
    PUB -->|Error| RETRY["Increment retry_count, record last_error\nleave PENDING for retry"]
```

## Channel Routing (`channels_for_event`)

- `taskflowx:events:workspace:<workspace_id>`: all workspace-scoped workflow and task events.
- `taskflowx:events:run:<workflow_run_id>`: all lifecycle events for a specific run.
- `taskflowx:events:run_logs:<workflow_run_id>`: `task.log` events for run log streaming.
- `taskflowx:events:workers`: `worker.heartbeat` and `worker.status` events.

## Health, Metrics, and Configuration

- **Container Port**: `8004` internal (`GET /health`, `GET /metrics`).
- **Key Settings** (`backend/app/core/config.py`):
  - `TASKFLOWX_REDIS_CHANNEL_PREFIX` (default `taskflowx:events`)
  - `TASKFLOWX_EVENT_RELAY_POLL_INTERVAL_SECONDS` (default `0.25`)
  - `TASKFLOWX_EVENT_RELAY_BATCH_SIZE` (default `100`)
  - `TASKFLOWX_EVENT_RELAY_CLAIM_TIMEOUT_SECONDS` (default `30`)
  - `TASKFLOWX_EVENT_RETENTION_HOURS` (default `168`)

## PowerShell Operations

```powershell
# Check event-relay container health and logs
docker compose ps event-relay
docker compose logs --tail 50 event-relay
```
