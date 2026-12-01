# 06 — Custom DAG and cron scheduler

## Implement
- DAG JSON format: nodes with unique key, registered task type, validated input, priority (high/normal/low), timeout, retry count; edges with source and target. Reject cycles, missing nodes, duplicate edges, invalid task types, invalid limits and graphs over documented caps. Use Kahn's algorithm O(V+E).
- Publish versions and snapshot run/task definitions; manual and cron run creation transactional. Scheduler loop scans eligible pending/retry tasks using bounded batches, row locks and SKIP LOCKED. Mark QUEUED and insert outbox message atomically. Only release all-success dependencies; resolve failures/skips deterministically; aggregate run status.
- Cron support: use a maintained cron parser, IANA timezone, UTC storage and deterministic DST policy (skip nonexistent local times; run repeated local time once by default). Verify parser behavior with tests, implement adapter if needed. Use explicit misfire policy (skip or bounded catch-up) and unique schedule occurrence. Two scheduler instances must not double-create a run.
- Retry semantics: max_attempts = 1 + max_retries. Exponential backoff with jitter and cap; persist retry_at. Handle expired running leases and stale QUEUED work with bounded recovery scan. Cancellation: block dispatch after request; cooperatively cancel running work; fence stale completion; aggregate terminal status.
- Define row-lock ordering and transaction boundaries. Test restart/recovery and avoid holding locks during network or task execution.

## Acceptance
Cycle/invalid graph tests; fork/join ordering; independent branch behavior after failure; retry due/not-due; scheduled occurrence dedup; cancellation vs completion; two concurrent scheduler replicas; restart picks up work. Use PostgreSQL integration tests for lock behavior.

## Prompt
Implement phase 06 from the architecture and this file. Build the scheduler rather than calling Celery/Airflow. Add unit/integration tests, state diagrams and examples. Verify acceptance before proceeding.

---

## Implemented in Phase 06

- **Custom DAG Engine**: [DAG_ENGINE.md](DAG_ENGINE.md) (`backend/app/scheduler/dag.py`)
- **Scheduler Algorithm & Concurrency**: [SCHEDULER_ALGORITHM.md](SCHEDULER_ALGORITHM.md) (`backend/app/scheduler/service.py`, `backend/app/scheduler/main.py`)
- **State Machines**: [TASK_STATE_MACHINE.md](TASK_STATE_MACHINE.md) (`backend/app/scheduler/state_machine.py`)
- **Cron Engine**: [CRON_SCHEDULING.md](CRON_SCHEDULING.md) (`backend/app/scheduler/cron.py`)
- **Outbox Contract**: [OUTBOX_MESSAGE_CONTRACT.md](OUTBOX_MESSAGE_CONTRACT.md)
- **Failure Recovery**: [FAILURE_RECOVERY.md](FAILURE_RECOVERY.md)
- **Testing & Demo Guide**: [SCHEDULER_TESTING_GUIDE.md](SCHEDULER_TESTING_GUIDE.md) (`scripts/demo_scheduler.py`, `examples/*.json`)
