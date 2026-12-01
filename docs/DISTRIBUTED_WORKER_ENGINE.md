# Distributed Worker Engine

Workers (`backend/app/worker/service.py`, `backend/app/worker/main.py`) are standalone asyncio processes with bounded concurrency (`TASKFLOWX_WORKER_CONCURRENCY`, default `4`) and bounded prefetch (`TASKFLOWX_WORKER_PREFETCH_COUNT`, default `8`).

## Worker Execution & ACK Lifecycle

```mermaid
sequenceDiagram
  autonumber
  participant Q as RabbitMQ Queue
  participant W as Worker
  participant DB as PostgreSQL

  Q->>W: Deliver OutboxDispatchMessage (no_ack=False)
  W->>DB: Short TX: SELECT task_runs FOR UPDATE + claim + fence_token + INSERT task_attempts
  DB-->>W: Claimed (or duplicate/cancelled -> ACK & skip)
  par Execute Outside TX
    W->>W: Run allowlisted handler (async / thread / process pool)
  and Lease Renewal Loop
    W->>DB: UPDATE lease_expires_at WHERE current_lease_token = :fence
  end
  W->>DB: Short TX: Fenced outcome commit (SUCCEEDED / RETRY_WAIT / FAILED) + TaskExecutionLog
  DB-->>W: Committed
  W->>Q: Manual ACK
```

## Execution Models & Cancellation Semantics
- **`async`**: Awaited on the asyncio event loop with `asyncio.timeout`; `asyncio.CancelledError` cancels cooperatively.
- **`thread`**: Executed in `ThreadPoolExecutor`; timeout/cancellation stops waiting on the future, though Python cannot forcefully kill a running OS thread.
- **`process`**: Executed in `ProcessPoolExecutor` for CPU-bound tasks (e.g., `analytics.calculate_statistics`), isolating CPU work from the event loop.
