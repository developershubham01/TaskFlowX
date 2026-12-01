# 10 — Testing, security and benchmarking

## Test matrix
| Layer | Cases |
|---|---|
| Unit | graph validation, state machine, cron/DST, retry math, schemas, role logic |
| Integration | real PostgreSQL transactions/locks, migrations, API auth, outbox confirms, RabbitMQ delivery, Redis replay |
| Resilience | scheduler race, duplicate delivery, killed worker, stale attempt, dispatcher crash, broker/Redis outage, cancellation race |
| UI | publish/run/monitor workflow, reconnect, error states, role views |
| Security | cross-workspace IDs, expired JWT, refresh reuse, forged WebSocket ticket, input limits, CORS/CSRF, log redaction |
| Load | concurrent manual triggers, mixed task priorities, scaling 1 vs 3 workers, DB query/index inspection |

Use pytest, async test tooling, real disposable services via Compose or Testcontainers, Playwright and Locust. Use deterministic fixtures and time control; avoid flaky fixed sleeps where possible. Add lint/type checks, dependency audit and secret scanning. Do not expose admin ports publicly. Enforce limits on nodes/edges, task inputs, requests, retries, timeouts, pagination and connection buffers. Review auth, state changes, locks and idempotency with explicit threat model. Do not use actual third-party systems for security testing.

## Benchmarks
Record hardware, service versions, concurrency, workload, duration, actual throughput, p50/p95 latency and errors. Compare 1 vs 3 workers with same workload; distinguish API latency from task completion. Document bottlenecks and results even if scaling is poor. Suggested target coverage for critical scheduler logic: 85% or higher, not a claim of achieved coverage.

## Acceptance
Critical cases pass, no known high-risk unresolved findings without disclosure, reproducible test commands and actual report. Unavailable checks must be marked NOT RUN.

## Prompt
Implement and run phase 10. Fix defects found before proceeding. Produce a real test and benchmark report; never invent measurements.
