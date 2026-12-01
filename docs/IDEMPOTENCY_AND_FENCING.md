# Idempotency & Attempt Fencing

## Defense-in-Depth Layers
1. **Outbox Uniqueness**: `uq_outbox_events_idempotency_key` (`task_dispatch:{task_run_id}:{dispatch_attempt}`) prevents duplicate outbox rows.
2. **Consumer Claim Guard**: Workers claim a `TaskRun` only when `state == QUEUED` and `dispatch_attempt == attempt_count + 1` under `SELECT ... FOR UPDATE`. Completed, running, or stale deliveries are acknowledged and ignored.
3. **Unique Attempt Fence Token**: Every `TaskAttempt` has a unique UUID `fence_token` stored on `task_runs.current_lease_token`.
4. **Fenced Outcome Commit**: Outcome updates check `WHERE id = :id AND state = 'RUNNING' AND current_lease_token = :fence_token`. Stale workers receive 0 updated rows and cannot overwrite newer attempts.
5. **External Side-Effect Limitation**: Exactly-once external side effects cannot be guaranteed by the broker or database alone without idempotency support in the external system; tasks receive `execution_idempotency_key` for downstream deduplication.
