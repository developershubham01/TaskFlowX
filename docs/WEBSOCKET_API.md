# TaskFlowX WebSocket API

The WebSocket server (`backend/app/api/ws.py`) streams real-time lifecycle events, task logs, and worker heartbeats using **single-use Redis-backed tickets**, **Origin validation**, **PostgreSQL replay**, and **bounded per-client queues**.

## Authentication Flow

Browsers cannot attach custom `Authorization` headers to standard WebSocket handshakes, and passing long-lived JWTs in URLs risks log leakage. TaskFlowX uses short-lived, single-use tickets:

```mermaid
sequenceDiagram
    participant C as Client
    participant API as FastAPI REST
    participant R as Redis
    participant WS as FastAPI WebSocket
    participant PG as PostgreSQL

    C->>API: POST /api/v1/ws/tickets (Bearer JWT + scope/resource_id)
    API->>API: Verify JWT + Workspace RBAC / Admin role
    API->>R: SETEX ticket:<token> 30s payload
    API-->>C: 201 {ticket, expires_in_seconds: 30}
    C->>WS: WS /api/v1/ws/runs/{run_id}?ticket=...&after_seq=0
    WS->>WS: Validate Origin header
    WS->>R: GETDEL ticket:<token> (single-use)
    WS->>PG: Replay execution_events WHERE sequence > after_seq
    WS-->>C: Replay frames + live Redis Pub/Sub frames
```

## Endpoints

| Route | Ticket Scope | Required Permission | Purpose |
|---|---|---|---|
| `POST /api/v1/ws/tickets` | `workspace`, `run`, `run_logs`, `workers` | Authenticated + scope RBAC | Mint single-use ticket (30s TTL) |
| `WS /api/v1/ws/workspaces/{workspace_id}` | `workspace` | `workspace:read` | All workflow/task events in workspace |
| `WS /api/v1/ws/runs/{run_id}` | `run` | `runs:read` | Lifecycle events for one workflow run |
| `WS /api/v1/ws/runs/{run_id}/logs` | `run_logs` | `logs:read` | Live `task.log` events for one run |
| `WS /api/v1/ws/workers` | `workers` | Admin / Owner | Live worker fleet heartbeats and status |

Query parameters on WebSocket routes:
- `ticket` (required): single-use ticket from `POST /api/v1/ws/tickets`.
- `after_seq` (optional, default `0`): replay all persisted events with `sequence > after_seq` before switching to live Redis Pub/Sub frames.

## Backpressure, Heartbeats, and Security

- **Origin Allowlist**: Connections with an `Origin` header not in `TASKFLOWX_CORS_ORIGINS` are rejected (`1008`).
- **Cross-Workspace Isolation**: Tickets are bound to `user_id`, `scope`, and `resource_id`; unauthorized users receive `403` on ticket minting.
- **Bounded Outbound Buffer**: Each connection uses an `asyncio.Queue(maxsize=ws_max_queue_size)` (default `256`). Slow consumers that overflow the buffer are closed with `1013` (Try Again Later) and can reconnect using `after_seq`.
- **Heartbeats**: Periodic server `ping` JSON frames keep idle proxies alive.

## PowerShell Quick Check

```powershell
# Run the live WebSocket demo against Docker Compose
cd backend
uv run --locked python ..\scripts\demo_realtime_monitoring.py
```
