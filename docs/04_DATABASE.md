# 04 — Database design and migrations

## Tables (UUID identifiers; UTC timestamps)
- users, workspaces, workspace_members (unique workspace/user; role).
- workflows (workspace, name, draft JSON, optimistic revision); workflow_versions (unique workflow/version; immutable DAG JSON and checksum).
- schedules (workspace, version, cron, timezone, enabled, next_fire_at, misfire policy).
- workflow_runs (workspace, version, trigger type, schedule reference, scheduled_for, request idempotency key, state, cancel_requested_at, last_event_seq).
- task_runs (run, node key, state, priority, attempt counter, max attempts, retry_at, current lease token/expiry, result reference); unique run/node.
- task_attempts (task_run, attempt number, worker, fence token, start/end, outcome/error); unique task_run/attempt.
- worker_heartbeats (worker ID, capabilities, capacity, last_seen).
- execution_events (run, sequence, event type, bounded payload, timestamp); unique run/sequence.
- outbox_messages (message ID, topic, payload, status, available_at, claim owner/expiry, published_at, attempts).
- refresh_sessions (hashed refresh token, user, expiry, rotation/revocation metadata) and demo artifacts (unique logical-task idempotency key).

## Implementation
SQLAlchemy typed models and Alembic migrations. Enforce foreign keys, tenant consistency through scoped service checks and composite constraints where useful, schedule occurrence uniqueness, scoped manual idempotency uniqueness, attempt/event uniqueness, state checks and query indexes (ready tasks, leases, schedules, outbox, run history). Keep published versions immutable in the API/service; use DB guard if appropriate. Use bounded JSON, no large binary payloads. Add transaction helpers and a data dictionary. Test against actual PostgreSQL, not SQLite as a substitute for locking tests.

## Acceptance
Fresh database migrates to head; migration rollback/upgrade tested on disposable DB; uniqueness and FK tests pass; draft/version isolation and transactional rollback verified.

## Prompt
Read phase 04 and architecture. Implement models, migrations, data access and tests. Do not start auth until database checks pass or blockers are documented.

---

## Implemented Schema & Data Dictionary (Phase 04)

All 17 domain tables use `UUID` primary keys (`uuid4`), timezone-aware UTC timestamps (`TIMESTAMPTZ`), explicit constraint naming conventions (`pk_`, `uq_`, `ck_`, `fk_`, `ix_`), and `JSONB` payloads.

### Naming Reconciliation
- `workspace_members` in the initial spec is implemented as `workspace_memberships` with an explicit `roles` table (`admin`, `operator`, `viewer`).
- `schedules` is implemented as `workflow_schedules`.
- `worker_heartbeats` is implemented as `worker_instances` (storing `last_heartbeat_at`, `capabilities`, `max_concurrency`, `active_tasks`, and `status`).
- `execution_events` is unified into `task_execution_logs` with a unique `(workflow_run_id, sequence)` constraint for monotonic per-run event replay.
- `outbox_messages` is implemented as `outbox_events`.
- `refresh_sessions` is deferred to Phase 05 (Auth & API); `audit_logs` and `idempotency_keys` are implemented in Phase 04.

### Tables Overview

| Table | Purpose | Key Constraints & Indexes |
|---|---|---|
| `users` | Registered platform accounts with scrypt password hashes | `uq_users_email`, `uq_users_username` |
| `roles` | RBAC role definitions (`admin`, `operator`, `viewer`) | `uq_roles_name`, `permissions` JSONB |
| `workspaces` | Tenant isolation boundary | `uq_workspaces_slug` |
| `workspace_memberships` | User-to-workspace role assignment | `uq_workspace_memberships_workspace_id_user_id`, `ix_workspace_memberships_user_workspace` |
| `workflows` | Mutable draft container with optimistic locking | `uq_workflows_workspace_id_name`, `lock_version >= 1`, `ix_workflows_workspace_active` |
| `workflow_versions` | Immutable published DAG snapshot + SHA-256 checksum | `uq_workflow_versions_workflow_id_version_number`, `version_number >= 1` |
| `task_definitions` | Registered task node config within a version | `uq_task_definitions_workflow_version_id_node_key`, retry/timeout bounds |
| `task_dependencies` | Directed DAG edges (`upstream -> downstream`) | `uq_task_dependencies_...`, `ck_task_dependencies_no_self_dependency` |
| `workflow_schedules` | Cron schedule with IANA timezone & misfire policy | `uq_workflow_schedules_workspace_id_name`, partial `ix_workflow_schedules_due` |
| `workflow_runs` | Execution instance of a published version | Partial unique `(schedule_id, scheduled_for)` and `(workspace_id, idempotency_key)` |
| `task_runs` | Per-node execution state, retries, and lease tracking | `uq_task_runs_execution_key`, `uq_task_runs_workflow_run_id_node_key`, partial ready/lease indexes |
| `task_attempts` | Individual fenced execution attempt | `uq_task_attempts_task_run_id_attempt_number`, `uq_task_attempts_fence_token` |
| `worker_instances` | Worker registration, capacity, and heartbeat | `uq_worker_instances_worker_key`, `ix_worker_instances_status_heartbeat` |
| `task_execution_logs` | Ordered per-run logs and execution events | `uq_task_execution_logs_workflow_run_id_sequence`, `ix_task_execution_logs_task_run` |
| `outbox_events` | Transactional outbox for reliable RabbitMQ dispatch | Partial `ix_outbox_events_pending`, `ix_outbox_events_claim_expiry` |
| `audit_logs` | Workspace-scoped operational/security audit trail | `ix_audit_logs_workspace_created`, `ix_audit_logs_actor_created` |
| `idempotency_keys` | Scoped request deduplication records | `uq_idempotency_keys_workspace_id_scope_idempotency_key`, `ix_idempotency_keys_expires_at` |

### Entity Relationship Diagram

```mermaid
erDiagram
  users ||--o{ workspace_memberships : "has"
  roles ||--o{ workspace_memberships : "assigned"
  workspaces ||--o{ workspace_memberships : "contains"
  workspaces ||--o{ workflows : "isolates"
  workflows ||--o{ workflow_versions : "snapshots"
  workflow_versions ||--o{ task_definitions : "defines"
  workflow_versions ||--o{ task_dependencies : "edges"
  task_definitions ||--o{ task_dependencies : "upstream/downstream"
  workflows ||--o{ workflow_schedules : "scheduled_by"
  workflow_versions ||--o{ workflow_schedules : "targets"
  workflow_versions ||--o{ workflow_runs : "executes"
  workflow_schedules ||--o{ workflow_runs : "triggers"
  workflow_runs ||--o{ task_runs : "contains"
  task_definitions ||--o{ task_runs : "instantiates"
  worker_instances ||--o{ task_runs : "leases"
  task_runs ||--o{ task_attempts : "attempts"
  worker_instances ||--o{ task_attempts : "executes"
  workflow_runs ||--o{ task_execution_logs : "emits"
  task_runs ||--o{ task_execution_logs : "logs"
  task_attempts ||--o{ task_execution_logs : "traces"
  workspaces ||--o{ outbox_events : "scopes"
  workspaces ||--o{ audit_logs : "scopes"
  users ||--o{ audit_logs : "actors"
  workspaces ||--o{ idempotency_keys : "scopes"
```
