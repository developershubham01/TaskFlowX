# 00 — Product requirements

## Product
TaskFlowX lets workspace users create DAGs of registered tasks, publish immutable versions, run manually or on a cron schedule, and observe execution across independent workers. The initial demo is a bounded ETL-style workflow: generate records → validate and transform in parallel → aggregate/store → report.

## Roles
- Workspace admin: invite/manage members, publish definitions, manage schedules, run/cancel workflows and inspect history.
- Operator: read definitions, trigger/cancel runs and inspect execution; no member or definition modification.
- Viewer: read-only access to permitted workspace data.

## Functional requirements
- Draft and immutable published workflow versions; node/edge validation; task type registry with input schema.
- Manual trigger with idempotency key, cron trigger with timezone, enable/disable schedules; run history and task attempt history.
- Parallel DAG branches, all-success joins, priority, retries with exponential backoff and jitter, timeouts, cancellation, dependency skipping and DLQ inspection.
- Multiple workers, heartbeats, leases/fencing, bounded concurrency and worker capability routing if implemented.
- Live execution timeline, persisted events, worker health, structured logs, metrics and accessible dashboard.
- Workspace authorization on REST, WebSocket, event replay and logs.

## Non-goals
Arbitrary code execution, untrusted multi-tenant sandboxing, exactly-once external side effects, full Airflow feature parity, cloud provisioning and large-scale production claims. Advanced autoscaling is optional. Use allowlisted registered tasks only.

## Acceptance targets (not achieved metrics)
Three worker processes run concurrently; an example DAG forks and joins correctly; killing a worker recovers an eligible task without a stale result overwriting the current attempt; duplicate delivery is safe; disabled schedules do not fire; live event stream reconnects and replays; cross-workspace access is rejected. Define and measure latency/throughput on your own machine; do not invent numbers.
