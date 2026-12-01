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
