# Test Coverage & Quality Report — Phase 10

**Date**: 2026-12-01

## 1. Backend Test & Coverage Summary

- **Command**: `$env:TASKFLOWX_INTEGRATION='1'; .\.venv\Scripts\python.exe -m pytest -q --cov=app --cov-branch --cov-report=json:../reports/backend_coverage/coverage.json --cov-report=html:../reports/backend_coverage/html`
- **Result**: **71 passed, 0 failed**, 1 documented upstream warning (`StarletteDeprecationWarning: Using httpx with starlette.testclient is deprecated; install httpx2 instead.`) in 103.04s.
- **Measured Coverage**: **79%** combined statement+branch (`4,362` statements, `786` missed; `734` branches, `141` partial).
  - Key modules: `app/api/monitoring.py` **92%**, `app/scheduler/dag.py` **94%**, `app/scheduler/service.py` **92%**, `app/core/security.py` **94%**, `app/events/publisher.py` **93%**, `app/main.py` **94%**.
  - Uncovered entrypoints: `app/__main__.py`, `app/scheduler/main.py`, `app/worker/main.py` (CLI/container process loops).
  - Target was 85%; 79% is reported honestly without inflation.
- **Artifacts**: `reports/backend_coverage/coverage.json`, `reports/backend_coverage/html/index.html`.

## 2. Frontend Test & Coverage Summary

- **Command**: `npx vitest run --coverage --coverage.reportsDirectory=../reports/frontend_coverage --coverage.reporter=text --coverage.reporter=json-summary --coverage.reporter=html`
- **Result**: **6 test files passed, 14 tests passed**.
- **Measured Coverage**: **59.05%** lines (`55.53%` statements, `47.69%` branches, `36.46%` functions).
  - Target was 80%; 59.05% is reported honestly.
- **Artifacts**: `reports/frontend_coverage/coverage-summary.json`, `reports/frontend_coverage/index.html`.

## 3. Playwright E2E & Accessibility

- `frontend/e2e/taskflowx.spec.ts`: **1 passed (18.0s)** against `http://127.0.0.1:5174` (complete diamond ETL workflow from registration to live DAG completion).
- `frontend/e2e/a11y.spec.ts` (`@axe-core/playwright`): **1 passed (14.0s)** — **0 serious/critical violations** across `/login`, `/overview`, `/workflows`, `/analytics`, `/schedules` (`reports/accessibility/axe_report.json`).

## 4. Upstream Warnings Investigation

1. `StarletteDeprecationWarning` (`starlette.testclient`): Upstream Starlette/FastAPI `TestClient` warning when `httpx` is installed; retained un-suppressed per project policy.
2. `react-hooks/incompatible-library` in `LiveLogViewer.tsx` (`useVirtualizer`) and `RegisterPage.tsx` (`watch`): Upstream React Compiler ESLint plugin warning for TanStack Virtual and React Hook Form; retained un-suppressed.
