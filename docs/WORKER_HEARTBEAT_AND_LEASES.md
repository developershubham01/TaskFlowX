# Worker Heartbeats, Execution Leases & Crash Recovery

## Lease & Recovery Flow

```mermaid
sequenceDiagram
  participant W1 as Worker 1 (crashes)
  participant DB as PostgreSQL
  participant S as Scheduler Watchdog
  participant W2 as Worker 2

  W1->>DB: Claim TaskRun (fence_token=F1, lease_expires_at=T+30s)
  Note over W1: Worker 1 crashes before renewing lease
  S->>DB: _recover_expired_leases() sees lease_expires_at <= now
  S->>DB: Mark Attempt 1 TIMED_OUT; clear F1; set TaskRun RETRY_WAIT
  S->>DB: Re-queue TaskRun -> QUEUED + OutboxEvent (attempt 2)
  W2->>DB: Claim TaskRun (fence_token=F2) and complete -> SUCCEEDED
  Note over W1,DB: If W1 wakes up and tries to commit with F1, 0 rows match -> FENCED!
```

- **Heartbeats**: Workers upsert `worker_instances` every `worker_heartbeat_interval_seconds` (default `5s`) with `ONLINE`, `BUSY`, `DRAINING`, or `OFFLINE`.
- **Stale Worker Watchdog**: The scheduler marks workers `OFFLINE` when `last_heartbeat_at` exceeds `worker_heartbeat_timeout_seconds` (default `20s`).
