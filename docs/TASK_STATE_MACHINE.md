# Task & Workflow State Machines

## Task State Transitions

```mermaid
stateDiagram-v2
  [*] --> PENDING
  PENDING --> QUEUED: All parents SUCCEEDED (logical READY)
  PENDING --> SKIPPED: Upstream FAILED/SKIPPED/CANCELLED
  PENDING --> CANCELLED: Run cancelled
  QUEUED --> RUNNING: Worker claims attempt (Phase 07)
  QUEUED --> FAILED: Stale/dispatch failure
  QUEUED --> CANCELLED: Run cancelled
  RUNNING --> SUCCEEDED: Worker commits result
  RUNNING --> RETRY_WAIT: Retryable failure & attempts < max
  RUNNING --> FAILED: Exhausted or non_retryable
  RUNNING --> CANCELLED: Cooperative cancel
  RETRY_WAIT --> QUEUED: next_retry_at <= now
  RETRY_WAIT --> FAILED: Exhausted
  RETRY_WAIT --> CANCELLED: Run cancelled
```

## Reconciliation Notes
- Logical `READY` corresponds to a `PENDING` `TaskRun` whose upstream parents are all `SUCCEEDED`. The scheduler evaluates `READY` in memory and atomically transitions it to `QUEUED` alongside `OutboxEvent` creation.
- Terminal states (`SUCCEEDED`, `FAILED`, `SKIPPED`, `CANCELLED`) are immutable; `transition_task_state()` raises `InvalidStateTransitionError` on any mutation attempt.
