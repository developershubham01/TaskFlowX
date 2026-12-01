# Chaos & Resilience Testing — Phase 10

**Date**: 2026-12-01

## 1. Verified Resilience Controls

- **Redis Outage Fallback for Auth Rate Limiting**: Verified in `backend/tests/unit/test_phase10_properties_and_security.py::test_rate_limiter_falls_back_to_memory_when_redis_down` — when Redis raises an exception, `RateLimiter` falls back to `InMemoryRateLimiterBackend` and still enforces `RateLimitExceededError` (HTTP `429`).
- **Existing Phase 06/07/08 Resilience Tests** (all passing in `pytest`):
  - Attempt fencing & stale lease rejection (`test_worker_and_dispatcher.py`, `test_worker_broker_integration.py`).
  - Scheduler concurrency, misfire handling, and outbox atomicity (`test_scheduler_integration.py`).
  - Event replay and cursor resynchronization (`test_phase08_realtime.py`).

## 2. Disruptive Container Outage Tests

- **Status**: **NOT RUN** destructively against the active dev containers (`postgres`, `rabbitmq`, `redis`, `scheduler`, `dispatcher`, `worker`) in this session to preserve live development state.
- **Manual Verification Commands (Disposable Environment)**:

```powershell
$docker = "$env:LOCALAPPDATA\Programs\DockerDesktop\resources\bin\docker.exe"
& $docker compose kill -s SIGKILL worker
# Observe lease expiry and recovery in scheduler/worker logs
& $docker compose up -d worker
```
