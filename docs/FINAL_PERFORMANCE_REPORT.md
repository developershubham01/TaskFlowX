# TaskFlowX — Final Performance & Test Report

**Report Date**: 2026-12-01  
**Test Hardware**: 12th Gen Intel(R) Core(TM) i5-12450HX (12 logical processors), 15.71 GB RAM, Windows 11 + Docker Desktop 4.100.1

## 1. Automated Test & Coverage Summary

| Suite | Result | Coverage | Notes |
|---|---|---|---|
| **Backend Pytest** (`TASKFLOWX_INTEGRATION=1`) | **74 passed**, 0 failed | **82% statements / 62% branches** (79% combined) | Includes unit, Hypothesis property, API E2E, scheduler, worker/broker, WS replay, and analytics (>200 runs) tests |
| **Frontend Vitest** | **18 passed** (7 files) | **69.89% lines** (`src/stores/` at 89.06%) | Includes RBAC, WS client, Zustand stores, DAG dagre layout, XSS log viewer, auth forms |
| **Playwright E2E** (Docker `5173`) | **2 passed** | — | Full 5-node diamond ETL tour (`12.9s`–`18.1s`) + `axe-core` accessibility audit (0 serious/critical issues) |
| **Playwright E2E** (Kubernetes `15173`) | **1 passed (13.9s)** | — | Full 5-node diamond ETL tour against Helm-deployed K8s cluster |

## 2. API Load Test (`scripts/locustfile.py`)

Workload: `GET /health/live` (3), `GET /api/v1/workspaces/{id}/workflows` (2), `GET /api/v1/workspaces/{id}/analytics` (2), `GET /api/v1/notifications` (1).

| Environment | Concurrency | Throughput | p95 Latency | Failures |
|---|---:|---:|---:|---:|
| Host Uvicorn (`127.0.0.1:8001`) | 10 users | 15.61 req/s | 130 ms | 0.00% |
| Host Uvicorn (`127.0.0.1:8001`) | 25 users | ~29.5 req/s | 440 ms | 0.00% |
| Host Uvicorn (`127.0.0.1:8001`) | 50 users | 50.53 req/s | 860 ms | 0.00% |
| **Docker Compose API (`127.0.0.1:8000`)** | **50 users** | **84.68 req/s** | **320 ms** | **0.00%** |

*Note: Measured in short local bursts; sustained production throughput is not claimed.*

## 3. WebSocket Concurrency (`scripts/ws_load_test.py`)

After fixing `redis_client` `max_connections` (`16` -> `max(64, ws_max_connections + 32)`) in `backend/app/main.py`:

| Concurrency | Succeeded | Failed | p50 Connect | p95 Connect |
|---:|---:|---:|---:|---:|
| **10 connections** | **10 / 10** | 0 | 262.83 ms | 304.07 ms |
| **25 connections** | **25 / 25** | 0 | 643.05 ms | 713.09 ms |
| **50 connections** | **50 / 50** | 0 | 973.63 ms | **1051.97 ms** |

## 4. Worker Scaling & Crash Recovery

- **Worker Scaling (`reports/benchmarks/worker_scaling.json`, 3 runs = 18 tasks per stage)**:
  - `1 worker`: `4.84s` (`3.72 tasks/s`, 0 failed)
  - `2 workers`: `5.22s` (`3.45 tasks/s`, 0 failed)
  - `3 workers`: `4.94s` (`3.64 tasks/s`, 0 failed)
  - *Observation*: For lightweight ~25ms demo tasks, scheduler/outbox polling intervals dominate total wall time (~5s), so scaling workers did not produce linear speedup on this small workload.
- **Crash Recovery**:
  - Docker Compose (`docker kill taskflowx-worker-1` mid-run): completed `SUCCEEDED` in **4.23s**.
  - Kubernetes (`kubectl delete pod taskflowx-worker-65cbc8d576-2z4tf` mid-run `19621d19...`): completed `SUCCEEDED` in **3.85s**.

## 5. Docker Image Sizes

- `taskflowx-api:latest`: **306 MB** (`python:3.12-slim` multi-stage)
- `taskflowx-frontend:latest`: **92.2 MB** (`nginxinc/nginx-unprivileged:stable-alpine`)
