# Scheduler Algorithm & Concurrent Coordination

## Scheduling Loop

```mermaid
flowchart TD
  TICK[Start Tick] --> CRON[Lock due schedules FOR UPDATE SKIP LOCKED]
  CRON --> CRON_INS[Create WorkflowRun + TaskRuns atomically]
  CRON_INS --> CONC[Snapshot active QUEUED/RUNNING concurrency]
  CONC --> RUNS[Lock PENDING/RUNNING runs FOR UPDATE SKIP LOCKED]
  RUNS --> CANCEL{cancel_requested_at set?}
  CANCEL -->|Yes| CANC_T[Cancel PENDING/RETRY_WAIT tasks]
  CANCEL -->|No| DAG[Build DagGraph & skip unresolvable tasks]
  DAG --> ELIG[Collect eligible PENDING + due RETRY_WAIT tasks]
  ELIG --> SORT[Sort by aging-adjusted priority + FIFO created_at]
  SORT --> DISP[Transition to QUEUED + insert OutboxEvent]
  CANC_T --> AGG[Aggregate WorkflowRun state]
  DISP --> AGG
  AGG --> HB[Upsert SchedulerInstance heartbeat + metrics]
```

## Priority, Aging, and Concurrency
- **Priority Ranks**: `CRITICAL (0) < HIGH (1) < NORMAL (2) < LOW (3)`.
- **FIFO Tie-Breaking**: Equal-priority tasks are ordered by `created_at ASC`.
- **Starvation Prevention (Aging)**: Every `scheduler_aging_seconds` (default `120s`) spent waiting boosts a task's effective priority rank by `1` (capped at `0`), preventing `LOW` tasks from starving under sustained `HIGH`/`CRITICAL` load.
- **Concurrency Limits**: Enforced across `global`, `workspace`, and `workflow` scopes against live `QUEUED + RUNNING` counts.
- **Time Complexity**: Graph construction and evaluation per run is $O(V + E)$; candidate sorting is $O(K \log K)$ where $K$ is the number of eligible tasks in the bounded batch.

## Concurrent Scheduler Coordination

```mermaid
sequenceDiagram
  participant S1 as Scheduler Instance A
  participant S2 as Scheduler Instance B
  participant DB as PostgreSQL

  par Concurrent Tick
    S1->>DB: SELECT ... FROM workflow_runs FOR UPDATE SKIP LOCKED
    S2->>DB: SELECT ... FROM workflow_runs FOR UPDATE SKIP LOCKED
  end
  Note over S1,DB: Instance A locks Run 1; Instance B skips Run 1 and locks Run 2
  S1->>DB: UPDATE task_runs -> QUEUED + INSERT outbox_events (idempotency_key)
  Note over DB: uq_outbox_events_idempotency_key guarantees at most 1 outbox row per attempt
```
