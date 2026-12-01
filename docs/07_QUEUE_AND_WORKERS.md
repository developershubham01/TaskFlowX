# 07 — RabbitMQ, distributed worker execution and recovery

## Implement
- Durable high/normal/low work queues, direct exchange, DLX and DLQ; persistent messages containing schema version, run/task/attempt/message ID only. Dispatcher claims outbox rows with expiry, publishes using confirms and mandatory routing, marks sent on confirm. Retry safely on broker outage; duplicates expected.
- Workers poll queues with a documented weighted policy (e.g. 4:2:1), bounded slots and fair fallback when a queue is empty. Use atomic claim and fencing token per attempt; heartbeat/extend lease, write outcome + durable event before ACK. Reject stale attempts and never update state with expired/replaced fence. Set task deadlines; run I/O asynchronously, CPU-heavy trusted tasks in bounded processes when implemented. A timed-out external side effect may already have happened: document and use idempotent tasks.
- Retry transient errors via persisted retry_at/outbox, not endless broker requeue loops. Permanent invalid broker messages go to DLQ; exhausted valid tasks become FAILED and may emit a diagnostic DLQ message through outbox (avoid re-execution on blind redrive). Use bounded backoff on infrastructure failures and keep recovery ownership clear. Redrive only after validation and authorization; create a new run or explicit audited attempt policy.
- Registered demo tasks: generate bounded records, validate, transform, aggregate/store and report. Validate inputs/outputs, no shell/code/URL execution, no real sensitive data. Stable logical-task idempotency key for DB effects with unique constraint. Heartbeat worker status and graceful shutdown; recover after process crash or broker reconnect. Multiple replicas share queue work; optional capability routing is a later enhancement if needed.

## Acceptance
Run three workers using Compose scaling (no fixed container_name or conflicting host ports). Verify parallel branches, duplicate messages, dispatcher crash between confirm and mark, worker kill before ACK, lease expiry, stale result rejection, timeout, retry cap, broker downtime, DLQ, and queue fairness. Demonstrate one logical DB effect under duplicate delivery. Do not claim exactly-once execution.

## Prompt
Implement phase 07 using the transactional outbox and fencing design from docs 01/06. Create broker topology, dispatcher and worker entrypoints. Run real RabbitMQ/PostgreSQL integration and failure tests; document any unavailable checks.

---

## Implemented in Phase 07

- **RabbitMQ Topology**: [RABBITMQ_ARCHITECTURE.md](RABBITMQ_ARCHITECTURE.md) (`backend/app/messaging/topology.py`, `backend/app/messaging/broker.py`)
- **Outbox Dispatcher**: [OUTBOX_DISPATCHER.md](OUTBOX_DISPATCHER.md) (`backend/app/messaging/dispatcher.py`)
- **Worker Engine & Executor**: [DISTRIBUTED_WORKER_ENGINE.md](DISTRIBUTED_WORKER_ENGINE.md) (`backend/app/worker/service.py`, `backend/app/worker/executor.py`, `backend/app/worker/main.py`)
- **Secure Task Registry**: [TASK_REGISTRY.md](TASK_REGISTRY.md) (`backend/app/worker/registry.py`, `backend/app/worker/tasks/*.py`)
- **Heartbeats, Leases & Fencing**: [WORKER_HEARTBEAT_AND_LEASES.md](WORKER_HEARTBEAT_AND_LEASES.md), [IDEMPOTENCY_AND_FENCING.md](IDEMPOTENCY_AND_FENCING.md)
- **Retries & DLQ**: [RETRY_AND_DEAD_LETTER_QUEUE.md](RETRY_AND_DEAD_LETTER_QUEUE.md) (`dead_letter_events` in `f5297350c233`)
- **Scaling & Testing**: [WORKER_SCALING_GUIDE.md](WORKER_SCALING_GUIDE.md), [EXECUTION_TESTING_GUIDE.md](EXECUTION_TESTING_GUIDE.md)
