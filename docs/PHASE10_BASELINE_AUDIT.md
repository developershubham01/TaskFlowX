# Phase 10 — Baseline Audit

**Audit Date**: 2026-12-01  
**Host Hardware**: 12th Gen Intel(R) Core(TM) i5-12450HX (12 logical processors), 15.71 GB RAM, Windows Docker Desktop.

## 1. Baseline Test & Coverage Measurements

| Layer | Command | Result | Coverage |
|---|---|---|---|
| Backend (`pytest`) | `uv run --locked python -m pytest --cov=app --cov-branch` | 63 passed, 1 warning (`StarletteDeprecationWarning`) in 66.70s | **79%** combined (4,240 stmts, 780 missed; 702 branches, 136 missed) |
| Frontend (`vitest`) | `npx vitest run --coverage` | 6 files, 14 tests passed in 8.48s | **59.94%** lines (`56.12%` stmts, `48.95%` branches, `36.98%` funcs) |
| Playwright E2E | `npx playwright test` | 1 monolithic tour passed in 9.4s | Covers happy path only; lacks split specs, negative auth/RBAC, and axe-core |

## 2. Baseline Findings & Improvement Priorities

1. **Auth Rate Limiting Fail-Open on Redis Outage (`backend/app/core/rate_limit.py`)**:
   - *Finding*: `RateLimiter.check()` catches Redis exceptions and returns without enforcing any fallback limit, disabling brute-force protection if Redis is unavailable.
   - *Priority*: High — add a TTL-aware in-memory fallback limiter so brute-force protection remains active per API worker during Redis outages.
2. **HTTP Request Body Size Limit**:
   - *Finding*: FastAPI does not reject oversized JSON request bodies before parsing.
   - *Priority*: Medium — enforce a configurable `max_request_body_bytes` middleware check (`HTTP 413`) and bounded task `config`/`payload` sizes.
3. **Historical Analytics Truncation (`OverviewPage.tsx`, `AnalyticsPage.tsx`)**:
   - *Finding*: Charts aggregate only the latest 200 runs client-side.
   - *Priority*: High — add database-side time-bucketed analytics endpoint (`GET /api/v1/workspaces/{workspace_id}/analytics`) with hourly/daily buckets, duration percentiles, and date-range filtering.
4. **Session-Local Notifications (`notificationStore.ts`)**:
   - *Finding*: Notifications are stored only in Zustand browser memory and lost on page reload.
   - *Priority*: Medium — implement durable `notifications` table + REST endpoints (`/api/v1/notifications`) populated from durable lifecycle events, or document clearly. (We will implement durable `notifications`!)
5. **Database Indexes & Query Plans**:
   - *Finding*: Need `EXPLAIN ANALYZE` verification on workspace run analytics, execution history, scheduler eligibility, outbox, and event replay queries; add composite index on `(workspace_id, created_at)` / `(workspace_id, state, created_at)` on `workflow_runs` if sequential scans appear.
6. **Coverage & Property Testing**:
   - *Finding*: Backend at 79% (target >=85%), frontend at 59.94% (target >=80%), no Hypothesis property tests, no Locust load tests, no WebSocket load test, no Bandit/pip-audit/Trivy/Gitleaks reports, no backup/restore verification script, and no axe-core accessibility audit.
7. **Lint & Framework Warnings**:
   - *Finding*: `StarletteDeprecationWarning` in `starlette.testclient` (upstream Starlette/httpx), `react-hooks/incompatible-library` warnings for `useVirtualizer()` and `watch()`.
