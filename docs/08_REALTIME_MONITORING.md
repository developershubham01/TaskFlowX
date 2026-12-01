# 08 — WebSocket, durable events and observability

## Implement
- Persist state transition events with ordered per-run sequence inside the same transaction as state change. Event relay publishes hints to Redis; replay endpoint returns ordered, paginated events after a cursor.
- WebSocket `/api/v1/workspaces/{w}/runs/{id}/stream` requires a short-lived one-use scoped ticket minted via authenticated POST (ticket consumption atomic, do not log ticket), validate Origin and membership. Use DB reconciliation before/after subscribing and periodically; reconnect uses last sequence, clients deduplicate. Bound per-connection buffers and message size; disconnect slow consumers with recovery instructions. Recheck membership/session periodically and close revoked clients. Redis loss degrades to DB polling/replay rather than losing authoritative events.
- Structured JSON logs with correlation/run/task/attempt IDs, redact secrets and user data; optionally add a bounded persisted per-run log feed. Prometheus metrics: scheduler lag, task queue/run latency histograms, success/failure/retry counts, outbox backlog, active workers and lease expiry. Avoid high-cardinality IDs as metric labels. Provide Grafana dashboard and readiness/liveness distinction for each service.

## Acceptance
Live status updates; reconnect recovers missed events without duplicates; cross-workspace stream denied; slow clients bounded; Redis restart does not lose durable state; scrape metrics and confirm dashboard queries.

## Prompt
Implement phase 08 with durable replay and Redis as notification only. Add security and reconnect tests and local monitoring configuration.
