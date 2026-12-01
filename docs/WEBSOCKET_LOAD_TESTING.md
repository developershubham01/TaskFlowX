# WebSocket Load Testing Report

**Date**: 2026-12-01  
**Target**: `http://127.0.0.1:8001` (`POST /api/v1/ws/tickets` + `WS /api/v1/ws/workspaces/{workspace_id}`)  
**Script**: `scripts/ws_load_test.py`  
**Machine-Readable Results**: `reports/load_testing/ws_load_results.json`

## Measured Results

| Concurrency | Succeeded | Failed | p50 Connect Latency (ms) | p95 Connect Latency (ms) |
|---|---:|---:|---:|---:|
| 10 connections | 10 | 0 | 352.62 | 376.12 |
| 25 connections | 25 | 0 | 833.87 | 902.71 |
| 50 connections | 49 | 1 | 1383.09 | 1905.29 |

## Notes

- Each client obtained a single-use ticket from `POST /api/v1/ws/tickets` (`201 Created`) and held the WebSocket open for 1.0s before sending a `ping`.
- At 50 simultaneous connections against the single-process Uvicorn host API, 1 connection timed out/failed while 49 succeeded.
