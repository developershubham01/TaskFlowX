# 01 — System architecture

```mermaid
flowchart TD
  UI[React dashboard] --> API[FastAPI REST and WebSocket]
  API --> DB[(PostgreSQL)]
  SCH[DAG and cron scheduler] <--> DB
  OUT[Outbox dispatcher] <--> DB
  OUT --> MQ[RabbitMQ priority queues]
  MQ --> W1[Worker 1]
  MQ --> W2[Worker 2]
  MQ --> W3[Worker 3]
  W1 --> DB
  W2 --> DB
  W3 --> DB
  DB --> EV[Durable event relay]
  EV --> RED[(Redis pubsub)]
  RED --> API
  API --> UI
  MQ --> DLQ[Dead letter queue]
  MET[Prometheus] --> GRAF[Grafana]
  MET -. scrape .-> API
  MET -. scrape .-> SCH
  MET -. scrape .-> OUT
  MET -. scrape .-> W1
```

## Reliability model
PostgreSQL owns states, workflow versions, run creation, attempts, leases, events and outbox. RabbitMQ durable queues carry persistent messages with identifiers only. Outbox dispatcher uses database claims with expiry, publisher confirms and retries; a crash after publish before marking sent can duplicate delivery. Workers atomically claim a matching queued attempt, assign a fencing token and lease, execute outside transaction, and update state only if token/state still match. Commit outcome and event before acknowledging the broker. On DB outage, do not acknowledge an uncommitted result. Duplicate/obsolete messages can be acknowledged only after a durable state check. A running duplicate is acknowledged only if durable lease recovery guarantees re-enqueue on expiry. No external exactly-once guarantee; use stable logical-task idempotency keys where effects occur. A watchdog recovers expired attempts and stale queued work. Use outbox for recovery enqueue too. Redis loss must not break durable workflow execution.

## DAG policy
Kahn topological sort rejects cycles. All upstream tasks must succeed to release a child. Terminal failure/cancellation makes descendants skipped once resolved; unrelated branches may finish. A run is successful only if all tasks succeed; failed if any terminal failure; explicit cancellation takes precedence once remaining work settles. No new tasks dispatch after cancellation. Running task cancellation is cooperative; stale results are fenced.

```mermaid
flowchart TD
 A[Generate demo data] --> B[Validate]
 A --> C[Transform]
 B --> D[Aggregate and store]
 C --> D
 D --> E[Generate report]
```

## Task state machine
PENDING → QUEUED → RUNNING → SUCCEEDED; RUNNING → RETRY_WAIT → QUEUED; exhausted retries → FAILED. PENDING → SKIPPED when dependencies cannot succeed. Nonterminal tasks may become CANCELLED through the cancellation protocol. Every transition checks current state/attempt and writes a durable event transactionally.

## Scheduling and concurrency
Use row locks and `FOR UPDATE SKIP LOCKED` for short transactions; no network I/O under locks. Cron is stored with IANA timezone; store UTC occurrences, define DST handling and misfire policy. Deduplicate scheduled runs with `(schedule_id, scheduled_for)` and manual requests with scoped idempotency keys. Three work queues support priorities with weighted polling; avoid starvation and unbounded prefetch. Worker pools use bounded async tasks for I/O and explicitly bounded subprocess/process pools for trusted CPU tasks where justified. Avoid blocking the async event loop. No requirement to implement arbitrary task isolation.

## Event delivery
Allocate monotonically increasing sequence numbers per run in PostgreSQL (serialize allocation on run row). Durable relay sends notifications to Redis after commit; reconnect and periodic reconciliation fetch missing events from DB, so Redis notifications are only hints. Clients deduplicate by sequence. Logs and events are workspace-scoped; avoid sensitive payloads.

## Example sequence
```mermaid
sequenceDiagram
 participant U as User
 participant A as API
 participant D as PostgreSQL
 participant S as Scheduler
 participant O as Dispatcher
 participant Q as RabbitMQ
 participant W as Worker
 U->>A: Trigger workflow with idempotency key
 A->>D: Create run and task instances
 S->>D: Mark ready task QUEUED and insert outbox
 O->>D: Claim outbox row
 O->>Q: Publish persistent task message
 Q-->>O: Publisher confirm
 O->>D: Mark published
 Q->>W: Deliver task attempt
 W->>D: Claim attempt and lease
 W->>W: Execute registered task
 W->>D: Commit outcome and durable event
 W->>Q: ACK
 S->>D: Release eligible successors
 A-->>U: WebSocket event or replay
```
