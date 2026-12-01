# Worker Scaling Benchmark — Phase 10

**Date**: 2026-12-01  
**Target**: Docker Compose stack (`http://127.0.0.1:8000`)  
**Script**: `scripts/worker_scaling_benchmark.py`  
**Artifacts**: `reports/benchmarks/worker_scaling.json`, `reports/benchmarks/worker_scaling.csv`

## Workload

- 3 concurrent runs of a 6-node parallel fan-out ETL workflow (`seed` -> 4 parallel `demo.transform_records` -> `sink`), totaling **18 tasks** per configuration.
- `worker_concurrency = 4` per worker container.

## Measured Results

| Workers | Runs | Total Tasks | Completion Time (s) | Throughput (tasks/s) | Failed Runs |
|---:|---:|---:|---:|---:|---:|
| **1** | 3 | 18 | 4.84 | 3.72 | 0 |
| **2** | 3 | 18 | 5.22 | 3.45 | 0 |
| **3** | 3 | 18 | 4.94 | 3.64 | 0 |

## Analysis

- All 3 configurations completed with `0` failed runs.
- Because each worker already runs `worker_concurrency=4` and each demo task executes in ~50ms, end-to-end completion time (~4.8–5.2s) is dominated by scheduler (`1.0s`) and outbox dispatcher (`0.5s`) polling intervals rather than worker CPU saturation.
- 3 worker replicas were restored after the benchmark.
