# TaskFlowX — Technical Design Document (TDD)

## 1. FastAPI Request Lifecycle

1. **Middleware Stack**: Request ID correlation (`X-Request-ID`), 1 MiB body-size guard (`HTTP 413`), structured JSON request logging (allowlisted metadata only), Prometheus HTTP histogram/counter instrumentation, and explicit-origin CORS.
2. **Dependency Injection**: Async SQLAlchemy `AsyncSession` per request, Redis client pool (`max_connections = max(64, ws_max_connections + 32)`), and `get_current_user` JWT bearer verification.
3. **RBAC Enforcement**: `WorkspaceService.require_permission(session, workspace_id, user_id, permission)` validates membership and role (`OWNER`, `ADMIN`, `OPERATOR`, `VIEWER`) before any workspace-scoped read or mutation.

## 2. Authentication & Authorization

- **Access Tokens**: Short-lived JWTs stored strictly in frontend memory (never `localStorage`).
- **Refresh Rotation**: `POST /api/v1/auth/refresh` reads the `HttpOnly` refresh cookie, validates the active `refresh_sessions` row, revokes it, and issues a rotated cookie + access token.
- **Rate Limiting**: Redis sliding-window rate limiter on auth endpoints with an automatic `InMemoryRateLimiterBackend` fallback on Redis outage.

## 3. DAG Validation, Kahn's Algorithm & Cron Scheduling

- **DAG Validation ($O(V+E)$)**: Uses Kahn's topological sort (`in_degree == 0` queue) to reject cycles, missing node keys, duplicate node keys, and self-loops before persisting a `WorkflowVersion`.
- **Execution Progression**: Root nodes (`in_degree == 0`) transition to `QUEUED` and emit `outbox_messages` in the same DB transaction as `WorkflowRun` creation. When a task succeeds, downstream tasks whose upstream dependencies are all `SUCCEEDED` are enqueued atomically.
- **Cron Scheduling**: `croniter` computes `next_run_at` in UTC/configured timezone; `MisfirePolicy` (`SKIP`, `FIRE_ONCE`, `CATCH_UP`) handles downtime; unique `(schedule_id, scheduled_for)` prevents duplicate runs if multiple schedulers run concurrently.

## 4. Transactional Outbox, RabbitMQ & Distributed Workers

- **Transactional Outbox**: `OutboxDispatcher` polls `outbox_messages` using `FOR UPDATE SKIP LOCKED`, publishes to RabbitMQ exchange `taskflowx.tasks` (priority `0–9`, dead-letter exchange `taskflowx.dlx`), and marks rows `PUBLISHED`.
- **Allowlisted Task Registry**: Workers execute only registered Python callables (`demo.generate_records`, `demo.validate_records`, `demo.transform_records`, `demo.aggregate_store`, `demo.generate_report`, etc.) — never arbitrary user-supplied shell or `eval`.
- **Leases, Fencing & Crash Recovery**: On claim, a worker creates a `TaskAttempt` with a UUID `fence_token` and `lease_expires_at`. Heartbeats renew the lease. If a worker crashes (`SIGKILL` / pod eviction), the Scheduler's lease sweeper marks expired attempts `TIMED_OUT`, increments attempt count, and schedules a bounded exponential-backoff retry (or `FAILED` + persistent `Notification` when retries are exhausted). Any late write from the crashed worker fails `WHERE fence_token = :token`.

## 5. Real-Time Monitoring (Redis Pub/Sub + WebSockets)

- **One-Time WS Tickets**: `POST /api/v1/ws/ticket` stores a short-lived ticket in Redis (`WsTicketStore`), avoiding JWTs in WebSocket query URLs.
- **Durable Event Replay**: Domain mutations write `execution_events` in the same transaction. `EventRelay` publishes them to Redis Pub/Sub. On reconnect with `last_seq`, the WS handler replays missed events from PostgreSQL before streaming live events over a bounded per-connection `asyncio.Queue` (disconnecting slow consumers cleanly).

## 6. Frontend, Kubernetes & Observability

- **Frontend**: React 19, TypeScript, Vite, Tailwind CSS, React Flow (DAG builder + dagre auto-layout), TanStack Query, Zustand, Recharts, virtualized `LiveLogViewer`.
- **Kubernetes**: Helm chart (`infrastructure/helm/taskflowx`) with `StatefulSet`s (`postgres`, `rabbitmq`, `redis`), `Job` (`alembic upgrade head`), `Deployment`s (`api`, `scheduler`, `dispatcher`, `event-relay`, `worker`, `frontend`), and Nginx CoreDNS `resolver 10.96.0.10`.
- **Observability**: Prometheus scrapes `/metrics` (11 targets in Compose), Grafana loads 6 provisioned dashboards, Alertmanager loads 14 alert rules, and Grafana Alloy ships container logs to Loki.
