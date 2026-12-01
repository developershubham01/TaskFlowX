# Failure Recovery & Cancellation

## Handled Scenarios (Phase 06)
- **Scheduler Crash / Interrupted Transaction**: PostgreSQL rolls back uncommitted transactions; on restart, `PENDING` runs and `RETRY_WAIT` tasks remain intact and are picked up on the next tick.
- **Concurrent Schedulers**: `FOR UPDATE SKIP LOCKED` on `workflow_schedules` and `workflow_runs`, combined with `uq_workflow_runs_schedule_occurrence` and `uq_outbox_events_idempotency_key`, prevents duplicate run or outbox creation.
- **Cancellation Propagation**: When `workflow_runs.cancel_requested_at` is set, the scheduler cancels all `PENDING` and `RETRY_WAIT` tasks, refuses new dispatches, and marks the `WorkflowRun` `CANCELLED` once no `QUEUED`/`RUNNING` tasks remain.
- **Dependency Failure**: Downstream `PENDING` tasks of any `FAILED`, `SKIPPED`, or `CANCELLED` task are marked `SKIPPED` while disconnected branches continue.

## Deferred to Phase 07
- Worker heartbeat expiry detection, running-task lease recovery, attempt fencing, and cooperative cancellation of in-flight worker tasks belong to Phase 07.
