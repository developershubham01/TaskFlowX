# Phase 10 — Remaining Tasks & Completion Tracker

**Updated**: 2026-12-01  
**Docker CLI Access**: Verified working via `"$env:LOCALAPPDATA\Programs\DockerDesktop\resources\bin\docker.exe"` (Docker Engine 29.9.3, 19 containers running).

## Completed in Phase 10

- [x] Database migration `5edb2c852910` (`notifications` table, notification indexes, `ix_workflow_runs_workspace_created` analytics index) verified applied in PostgreSQL.
- [x] Duplicate `Notification` ORM model definitions removed from `backend/app/db/models.py`; `NotificationRead` and `mark_notification_read` (`session.flush()`) fixed in `backend/app/api/monitoring.py`.
- [x] Persistent notifications wired end-to-end (`GET /api/v1/notifications`, `POST /api/v1/notifications/{id}/read`, `POST /api/v1/notifications/read-all`, `notificationStore.ts`, `AppShell.tsx`).
- [x] Historical server-side analytics (`GET /api/v1/workspaces/{id}/analytics`) wired to `AnalyticsPage.tsx` with `range` (`24h`/`7d`/`30d`/`90d`/`all`) and `granularity` (`hour`/`day`) controls.
- [x] Rate limiter Redis-outage in-memory fallback and HTTP 413 body-size limit verified with unit tests.
- [x] Hypothesis property-based tests added (`tests/unit/test_phase10_properties_and_security.py`).
- [x] Security audits executed (`bandit`, `pip-audit`, `npm audit`) and saved under `reports/security/`.
- [x] Locust API load tests (10, 25, 50 concurrent users) and WebSocket load tests (10, 25, 50 concurrent connections) executed against `http://127.0.0.1:8001`.
- [x] PostgreSQL `EXPLAIN ANALYZE` query plans inspected.
- [x] PostgreSQL backup and disposable restore verification script (`scripts/backup_restore_verify.ps1`) created and verified.
- [x] `axe-core` Playwright accessibility audit (`frontend/e2e/a11y.spec.ts`) added and executed.

## Remaining / Future Improvements

- [ ] **Rebuild Docker images**: Rebuild `api`, `scheduler`, `dispatcher`, `worker`, `event-relay`, and `frontend` images (`docker compose up -d --build`) so containers run the latest Phase 10 code instead of the earlier 6-hour-old image.
- [ ] **Coverage expansion**: Backend branch+statement coverage is ~78% (target 85%); frontend line coverage is 59.05% (target 80%). Additional component/page tests for `WorkflowBuilderPage`, `RunDetailPage`, and `SchedulesPage` would raise coverage above 80%.
- [ ] **Optional scanners**: `gitleaks` and `trivy` binaries are not installed on the Windows host; secret/image scanning remains to be run in CI (Phase 11).
- [ ] **Worker scaling benchmark (1 vs 2 vs 3 vs 5 workers)** & **disruptive chaos tests** (broker/DB outage): Not run destructively against the live dev stack; documented in `docs/CHAOS_TESTING.md` and `docs/PERFORMANCE_BENCHMARKS.md`.
