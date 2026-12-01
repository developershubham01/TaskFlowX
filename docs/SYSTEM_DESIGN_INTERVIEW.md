# TaskFlowX — System Design Interview Preparation

## 1. Requirements & Capacity Assumptions
- **Functional**: Visual DAG authoring, $O(V+E)$ cycle validation, workflow versioning, cron + manual/API triggers, parallel task execution, bounded retries, crash recovery, live WebSocket status/logs, RBAC, audit logs, analytics.
- **Non-Functional**: Durable state across process crashes, tenant/workspace isolation, at-least-once task dispatch with fenced state writes, horizontal worker scaling.
- **Measured Local Baseline**: Single-node Docker Compose API achieved `84.68 req/s` (`320 ms` p95) at 50 concurrent users and `50/50` concurrent WebSocket connections (`1051.97 ms` p95 connect).

## 2. Core System Design Q&A (Implemented vs. Hypothetical Scaling)

### Why RabbitMQ instead of direct API execution?
Direct API execution ties HTTP request lifetimes to long-running tasks, drops work on API restarts, and offers no backpressure or priority queuing. RabbitMQ decouples submission (`POST /runs`) from execution, supports `x-max-priority` (`0–9`), manual ACKs, and dead-letter exchanges (`taskflowx.dlx`).

### Why PostgreSQL instead of Redis for authoritative state?
Redis is optimized for ephemeral low-latency caching, rate limits, and Pub/Sub, not relational ACID invariants. PostgreSQL enforces foreign keys, unique deduplication (`(schedule_id, scheduled_for)`, `(workspace_id, idempotency_key)`), row locks (`FOR UPDATE SKIP LOCKED`), and atomic outbox/event commits.

### Why implement a custom DAG scheduler?
Building Kahn's $O(V+E)$ topological validator and dependency evaluator directly on PostgreSQL gives full control over immutable workflow versioning, diamond join synchronization, priority propagation, and attempt fencing without Celery/Airflow operational baggage.

### How do workers execute tasks concurrently?
Each worker process consumes from RabbitMQ with bounded prefetch (`aio-pika`), runs allowlisted Python tasks in an async/executor pool, and multiple worker replicas (`--scale worker=3` in Compose, `replicas: 3` in K8s) compete fairly on the shared queue.

### How do you prevent duplicate active attempts?
PostgreSQL enforces `UniqueConstraint("task_run_id", "attempt_number")` and `UniqueConstraint("fence_token")` on `task_attempts`, and only `PENDING`/`RETRY_WAIT` tasks transition to `QUEUED` inside serializable/locked transactions.

### How does the transactional outbox work?
When `WorkflowRun` or downstream `TaskRun` rows are created/retried, `outbox_messages` rows are inserted in the **same PostgreSQL transaction**. `OutboxDispatcher` polls `PENDING` rows with `FOR UPDATE SKIP LOCKED`, publishes to RabbitMQ, and marks them `PUBLISHED`.

### How do execution leases and fencing tokens work?
A worker claims an attempt with `lease_expires_at = now + lease_ttl` and a UUID `fence_token`, renewing the lease via heartbeats. Every state commit checks `WHERE id = :attempt_id AND fence_token = :token AND outcome = 'RUNNING'`.

### What happens when a worker crashes?
Heartbeats stop. Once `lease_expires_at < now`, the Scheduler's lease sweeper marks that attempt `TIMED_OUT`, and either schedules a retry (with backoff + a new `fence_token`) or fails the task if `attempt_count >= max_retries`. If the crashed worker somehow wakes up later, its stale `fence_token` matches 0 rows.

### Can the system guarantee exactly-once external side effects?
**No.** RabbitMQ + Outbox provides **at-least-once** delivery. PostgreSQL state transitions are fenced (effectively once for DB state), but external HTTP/storage side effects inside tasks must use idempotency keys.

### How would the platform scale to a larger cluster? *(Hypothetical Beyond Local)*
1. Multi-replica FastAPI behind an Ingress load balancer (stateless via PostgreSQL + Redis).
2. KEDA ScaledObject scaling worker pods from `0..N` based on RabbitMQ queue depth.
3. PostgreSQL read replicas for `/analytics` and `/logs` queries, plus partitioning `task_execution_logs` and `execution_events` by time.
4. Replacing short-interval outbox/relay polling with `LISTEN/NOTIFY` or Debezium CDC.

### What limitations remain?
See [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md): 4 CRITICAL upstream `nginx 1.30.6-r1` CVEs block public production, HPA/KEDA runtime autoscaling is unverified locally, and outbox/relay polling intervals limit minimum task-hop latency.
