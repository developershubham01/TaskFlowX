# 08 — WebSocket, durable events and observability

## Implement
- Persist state transition events with ordered per-run sequence inside the same transaction as state change. Event relay publishes hints to Redis; replay endpoint returns ordered, paginated events after a cursor.
- WebSocket `/api/v1/workspaces/{w}/runs/{id}/stream` requires a short-lived one-use scoped ticket minted via authenticated POST (ticket consumption atomic, do not log ticket), validate Origin and membership. Use DB reconciliation before/after subscribing and periodically; reconnect uses last sequence, clients deduplicate. Bound per-connection buffers and message size; disconnect slow consumers with recovery instructions. Recheck membership/session periodically and close revoked clients. Redis loss degrades to DB polling/replay rather than losing authoritative events.
- Structured JSON logs with correlation/run/task/attempt IDs, redact secrets and user data; optionally add a bounded persisted per-run log feed. Prometheus metrics: scheduler lag, task queue/run latency histograms, success/failure/retry counts, outbox backlog, active workers and lease expiry. Avoid high-cardinality IDs as metric labels. Provide Grafana dashboard and readiness/liveness distinction for each service.

## Acceptance
Live status updates; reconnect recovers missed events without duplicates; cross-workspace stream denied; slow clients bounded; Redis restart does not lose durable state; scrape metrics and confirm dashboard queries.

## Prompt
Implement phase 08 with durable replay and Redis as notification only. Add security and reconnect tests and local monitoring configuration.

## Implemented Phase 08 Status

- **Durable Event Log & Relay**: `stream_cursors` and `execution_events` (`f10775affedc`) record ordered per-stream lifecycle events in the same transaction as workflow/task state changes, and `backend/app/events/relay.py` (`event-relay` service, port `8004`) claims and publishes notifications to Redis Pub/Sub.
- **WebSocket Streaming**: `POST /api/v1/ws/tickets` issues single-use Redis-backed tickets (`TTL` configurable), and `/api/v1/ws/{workspaces/{workspace_id},runs/{run_id},runs/{run_id}/logs,workers}` validate Origin/membership, replay missed sequences from PostgreSQL (`after_seq`), enforce bounded outbound queues, and send heartbeats.
- **Monitoring REST APIs**: `/api/v1/monitoring/{overview,workspaces/{workspace_id},workers,queues,scheduler,dispatcher}`, `/api/v1/runs/{run_id}/events`, `/api/v1/runs/{run_id}/snapshot`, and `/api/v1/runs/{run_id}/logs?level=&search=`.
- **Observability Stack**: Prometheus (`/metrics` on `api`, `scheduler`, `dispatcher`, `worker`, `event-relay`, plus `postgres-exporter`, `redis-exporter`, `rabbitmq:15692`), Alertmanager with 14 rules, 6 provisioned Grafana dashboards (`tfx-overview`, `tfx-workers`, `tfx-rabbitmq`, `tfx-perf`, `tfx-api-ws`, `tfx-db-redis`), optional `logging` profile (Loki + Alloy), and dynamic-DNS Nginx proxy (`frontend/nginx.conf`).
- **Detailed Phase 08 Documentation**:
  - [REALTIME_EVENT_ARCHITECTURE.md](REALTIME_EVENT_ARCHITECTURE.md)
  - [WEBSOCKET_API.md](WEBSOCKET_API.md)
  - [REDIS_EVENT_RELAY.md](REDIS_EVENT_RELAY.md)
  - [EVENT_REPLAY_AND_RECOVERY.md](EVENT_REPLAY_AND_RECOVERY.md)
  - [PROMETHEUS_METRICS.md](PROMETHEUS_METRICS.md)
  - [GRAFANA_DASHBOARDS.md](GRAFANA_DASHBOARDS.md)
  - [CENTRALIZED_LOGGING.md](CENTRALIZED_LOGGING.md)
  - [MONITORING_ALERTS.md](MONITORING_ALERTS.md)
  - [MONITORING_TESTING_GUIDE.md](MONITORING_TESTING_GUIDE.md)
  - [OBSERVABILITY_ARCHITECTURE.md](OBSERVABILITY_ARCHITECTURE.md)
