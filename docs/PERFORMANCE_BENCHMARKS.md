# Performance Benchmarks — Phase 10

**Date**: 2026-12-01  
**Hardware**: 12th Gen Intel(R) Core(TM) i5-12450HX (12 logical processors), 15.71 GB RAM, Windows 11 + Docker Desktop 4.100.1  
**Target API**: `http://127.0.0.1:8001` (single-process Uvicorn host API backed by Docker PostgreSQL 17, RabbitMQ 4, Redis 8)

## 1. Locust API Load Test (`scripts/locustfile.py`)

Workload mix: `GET /health/live` (weight 3), `GET /api/v1/workspaces/{id}/workflows` (weight 2), `GET /api/v1/workspaces/{id}/analytics` (weight 2), `GET /api/v1/notifications` (weight 1), `wait_time = between(0.2, 0.8)`, 8s per stage.

| Concurrency | Total Requests | Failures | Throughput (req/s) | p50 (ms) | p95 (ms) | p99 (ms) |
|---|---:|---:|---:|---:|---:|---:|
| **10 users** | 97 | 0 (0.00%) | 15.61 | 29 | 130 | 160 |
| **25 users** | 236 | 0 (0.00%) | ~29.5 | 48 | 440 | 510 |
| **50 users** | 374 | 0 (0.00%) | 50.53 | 200 | 860 | 1000 |

*(Note: 100-user stage was not run against the single-process dev Uvicorn instance; at 50 users p95 reached 860 ms due to single-process Python event loop saturation.)*

## 2. Worker Scaling Benchmarks (1 vs 2 vs 3 vs 5 Workers)

- **Status**: **NOT RUN** as an isolated comparative benchmark in this session.
- **Reason**: The live Docker Compose stack runs 3 `worker` containers (`taskflowx-worker-1..3`), and scaling up/down destructively during live E2E verification was deferred.
- **How to run manually in PowerShell**:

```powershell
$docker = "$env:LOCALAPPDATA\Programs\DockerDesktop\resources\bin\docker.exe"
foreach ($n in 1, 2, 3, 5) {
  & $docker compose up -d --scale worker=$n worker
  # Trigger identical workflow runs and measure completion duration
}
& $docker compose up -d --scale worker=3 worker
```
