# TaskFlowX — Database Architecture

## Overview

TaskFlowX uses **PostgreSQL 17** with **SQLAlchemy 2.0 (async `psycopg`)** and **Alembic** migrations (`24` domain and metadata tables at revision `5edb2c852910`). PostgreSQL is the single source of truth for workflow definitions, run states, task attempts, leases, fencing tokens, transactional outbox messages, durable execution events, notifications, and audit logs.

## Alembic Migration Chain

| Revision | Summary |
|---|---|
| `9a091071fb7a` | Phase 04 initial domain schema (users, workspaces, workflows, versions, nodes, edges, runs, task_runs, attempts, logs, schedules, workers, audit_logs) |
| `8de2f4ef95a2` | Phase 05 `refresh_sessions` for JWT refresh token rotation & revocation |
| `ff79fea1e38d` | Phase 06 `outbox_messages`, scheduler/idempotency columns |
| `f5297350c233` | Phase 07 worker version & DLQ tracking |
| `f10775affedc` | Phase 08 `execution_events` & `stream_cursors` for durable WS replay |
| `5edb2c852910` | Phase 10 `notifications` table & composite analytics indexes for >200-run queries |

## Core Table Groups

1. **Identity & RBAC**: `users`, `refresh_sessions`, `workspaces`, `workspace_members` (`OWNER`, `ADMIN`, `OPERATOR`, `VIEWER`).
2. **Workflow Definitions**: `workflows`, `workflow_versions`, `workflow_nodes`, `workflow_edges`, `schedules`.
3. **Execution & Fencing**: `workflow_runs` (unique `(workspace_id, idempotency_key)` and `(schedule_id, scheduled_for)`), `task_runs`, `task_attempts` (unique `(task_run_id, attempt_number)` and `fence_token`, `lease_expires_at`), `task_execution_logs`, `worker_instances`.
4. **Messaging & Events**: `outbox_messages` (`PENDING` -> `CLAIMED` -> `PUBLISHED`), `execution_events` (monotonic sequence per run), `stream_cursors`.
5. **Governance & UX**: `audit_logs`, `notifications` (`user_id` + `workspace_id` scoped).

## Concurrency & Integrity Guarantees

- **Fenced Commits**: Worker result updates filter on `WHERE id = :attempt_id AND fence_token = :fence_token AND outcome = 'RUNNING'`, guaranteeing zero stale overwrites after lease expiration.
- **Skip-Locked Dispatch**: Outbox Dispatcher claims batches with `FOR UPDATE SKIP LOCKED` so multiple dispatchers never double-claim the same row.
- **Backup & Restore**: Verified in both Docker Compose (`scripts/backup_restore_verify.ps1`) and Kubernetes (`scripts/k8s_backup.ps1` + `scripts/k8s_restore_test.ps1`), restoring all 24 tables cleanly into disposable databases.
