# RabbitMQ Architecture & Queue Topology

TaskFlowX uses RabbitMQ 4 as an **at-least-once** work transport; PostgreSQL remains the single source of truth for task states, retry schedules, and results.

## Topology Diagram

```mermaid
flowchart LR
  DISP[Outbox Dispatcher] -->|Publisher Confirm + Mandatory| EX_T["Exchange: taskflowx.tasks (direct, durable)"]
  EX_T -->|tasks.critical| Q_C["taskflowx.tasks.critical (w=4)"]
  EX_T -->|tasks.high| Q_H["taskflowx.tasks.high (w=3)"]
  EX_T -->|tasks.normal| Q_N["taskflowx.tasks.normal (w=2)"]
  EX_T -->|tasks.low| Q_L["taskflowx.tasks.low (w=1)"]

  Q_C & Q_H & Q_N & Q_L -->|DLX on reject/nack| EX_D["Exchange: taskflowx.dlx (direct, durable)"]
  EX_D -->|tasks.dead| Q_D["taskflowx.tasks.dead (DLQ)"]

  Q_C & Q_H & Q_N & Q_L -->|Weighted 4:3:2:1 polling + manual ACK| W[Worker Replicas]
```

## Delivery & Ordering Semantics
- **Durability**: All exchanges and queues are `durable=True`; all messages use `DeliveryMode.PERSISTENT`.
- **Starvation Prevention**: Workers poll queues in a `4:3:2:1` weighted round-robin cycle (`critical:high:normal:low`) with immediate fallback when higher-priority queues are empty.
- **No Global Ordering Claim**: Concurrent competing consumers execute independent tasks in parallel; strict ordering is enforced by the DAG scheduler, not by RabbitMQ queues.
- **No Broker Retry Loops**: Workers ACK messages after committing `RETRY_WAIT` to PostgreSQL; the scheduler re-enqueues due retries via the transactional outbox.
