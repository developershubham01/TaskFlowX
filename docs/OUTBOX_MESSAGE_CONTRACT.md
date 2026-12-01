# Transactional Outbox Message Contract

## Architecture

```mermaid
flowchart LR
  SCH[Scheduler Tick] -->|Single PostgreSQL TX| TR["UPDATE task_runs SET state='QUEUED'"]
  SCH -->|Single PostgreSQL TX| OB["INSERT outbox_events (status='PENDING')"]
  OB -.->|Phase 07| DISP[Outbox Dispatcher]
  DISP -.->|Phase 07| MQ[RabbitMQ Priority Queues]
```

## Payload Schema (`schema_version: "1.0"`)
- `topic`: `tasks.critical` | `tasks.high` | `tasks.normal` | `tasks.low`
- `idempotency_key`: `task_dispatch:{task_run_id}:{dispatch_attempt}` (enforced unique via `uq_outbox_events_idempotency_key`)
- `payload`:
  - `event_id` (UUID string)
  - `event_type` (`"task.dispatch"`)
  - `schema_version` (`"1.0"`)
  - `workspace_id`, `workflow_run_id`, `task_run_id`, `workflow_version_id`
  - `node_key`, `task_type`, `config` (JSONB)
  - `priority` (`CRITICAL` | `HIGH` | `NORMAL` | `LOW`)
  - `dispatch_attempt` (integer >= 1)
  - `created_at` (ISO-8601 UTC timestamp)

`QUEUED` in `task_runs` indicates scheduler eligibility and durable outbox persistence; RabbitMQ broker confirmation and worker execution belong to Phase 07.
