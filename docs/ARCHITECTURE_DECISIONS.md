# TaskFlowX — Architecture Decision Records (ADRs)

## ADR-001: PostgreSQL as Authoritative State Store (Instead of Redis)
- **Decision**: Store all workflow definitions, runs, task attempts, leases, outbox messages, and durable events in PostgreSQL 17.
- **Rationale**: ACID transactions, row-level locking (`FOR UPDATE SKIP LOCKED`), unique constraints (`(schedule_id, scheduled_for)`, `(task_run_id, attempt_number)`), and relational joins prevent split-brain state loss on cache eviction or restart.

## ADR-002: RabbitMQ with Priority & Dead-Letter Exchanges (Instead of Redis Lists)
- **Decision**: Use RabbitMQ 4 (`taskflowx.tasks` + `taskflowx.dlx`) for task dispatch.
- **Rationale**: Native AMQP publisher confirms, manual consumer ACKs (`basic_ack`/`basic_nack`), per-queue `x-max-priority`, and dead-letter routing separate durable work queuing from Redis's ephemeral Pub/Sub role.

## ADR-003: Transactional Outbox Pattern
- **Decision**: Write `outbox_messages` inside the same PostgreSQL transaction as `TaskRun` creation/transition; relay asynchronously via `OutboxDispatcher`.
- **Rationale**: Eliminates dual-write race conditions where a DB commit succeeds but RabbitMQ publish fails (or vice versa).

## ADR-004: Execution Leases + Fencing Tokens
- **Decision**: Pair time-bounded `lease_expires_at` heartbeats with unique `fence_token` UUIDs on every `TaskAttempt`.
- **Rationale**: Leases detect dead workers; fencing tokens prevent a paused/GC-stalled zombie worker from overwriting a newer attempt's state.

## ADR-005: Custom Kahn's $O(V+E)$ DAG Engine
- **Decision**: Implement DAG validation and topological progression directly in Python + PostgreSQL rather than wrapping Celery Canvas or Airflow.
- **Rationale**: Full control over versioning, priority propagation, diamond joins, and atomic state transitions without external scheduler overhead.

## ADR-006: One-Time Redis WebSocket Tickets + Sequence Replay
- **Decision**: Exchange Bearer JWTs for short-lived Redis WS tickets (`POST /api/v1/ws/ticket`) and persist `execution_events` for replay.
- **Rationale**: Keeps JWTs out of server access logs/query strings and guarantees zero missed UI updates during brief network drops.

## ADR-007: Dynamic CoreDNS Upstream Resolution in Kubernetes Nginx
- **Decision**: Mount a Helm-managed `nginx.conf` using `resolver 10.96.0.10 valid=10s ipv6=off;` and a variable `$api_upstream` pointing to `api.<namespace>.svc.cluster.local:8000`.
- **Rationale**: Prevents Nginx startup failure or stale pod IP caching when the `api` Service restarts in Kubernetes.
