# TaskFlowX Event Replay and Recovery

Because Redis Pub/Sub is fire-and-forget, clients that disconnect, refresh the page, or get evicted for slow consumption (`1013`) must never lose workflow state or event history. TaskFlowX guarantees lossless recovery via **per-stream monotonic sequences** and **PostgreSQL replay + snapshot APIs**.

## Reconnect & Replay Protocol

```mermaid
sequenceDiagram
    participant C as Client (last seen seq = 1)
    participant API as FastAPI REST / WS
    participant PG as PostgreSQL (execution_events)
    participant R as Redis Pub/Sub

    Note over C: Network drop or page reload
    C->>API: GET /api/v1/runs/{run_id}/snapshot
    API->>PG: Fetch WorkflowRun + TaskRuns + MAX(sequence)
    API-->>C: Current state + last_event_seq = 17
    C->>API: WS /api/v1/ws/runs/{run_id}?ticket=...&after_seq=1
    API->>R: Subscribe to taskflowx:events:run:{run_id}
    API->>PG: SELECT * FROM execution_events WHERE sequence > 1 ORDER BY sequence ASC
    API-->>C: Replay events 2..17
    API-->>C: Deduplicate & stream any live events > 17
```

## REST Replay & Snapshot Endpoints

- **`GET /api/v1/runs/{run_id}/events?after_seq=0&limit=200`**:
  Returns ordered `ExecutionEvent` records for `run:<run_id>` with `sequence > after_seq`.
- **`GET /api/v1/runs/{run_id}/snapshot`**:
  Returns `{ "run": WorkflowRunRead, "task_runs": TaskRunRead[], "last_event_seq": int }`.
- **`GET /api/v1/runs/{run_id}/logs?after_seq=0&level=INFO&search=text&limit=200`**:
  Returns ordered `TaskExecutionLog` entries with optional `level` and case-insensitive `search` filtering.

## Deduplication Rule

When a WebSocket connection subscribes to Redis Pub/Sub *before* querying PostgreSQL for `sequence > after_seq`, an event emitted right at the boundary may appear in both the DB replay and the live Redis buffer. The WebSocket handler tracks `last_sent_seq` per connection and drops any live frame whose `sequence <= last_sent_seq`, guaranteeing strictly increasing delivery without gaps or duplicates.

## Verification Scripts

```powershell
cd backend
uv run --locked python ..\scripts\demo_websocket_reconnect.py
uv run --locked python ..\scripts\demo_event_replay.py
```
