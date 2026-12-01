# TaskFlowX — 100 Project-Specific Technical Interview Questions & Answers

---

## Project Introduction (1–10)

1. **What is TaskFlowX in one minute?**
   TaskFlowX is a distributed DAG task scheduling and workflow automation platform built with FastAPI, PostgreSQL, RabbitMQ, Redis, React Flow, Docker, and Kubernetes. Users design workflows visually, validate dependencies, run tasks across distributed workers, and monitor execution live over WebSockets.
2. **What problem inspired TaskFlowX?**
   Running multi-step pipelines inside synchronous web APIs fails when tasks take minutes, fail transiently, or a process crashes. TaskFlowX decouples submission from execution with durable database state and automatic crash recovery.
3. **Why did you build it as an end-to-end platform instead of a script?**
   To practice real distributed systems invariants: transactional outbox dispatch, lease-based crash recovery, fencing tokens, RBAC, and Kubernetes deployment.
4. **Who are the intended users and what roles exist?**
   Engineering teams organized into isolated workspaces with four RBAC roles: `OWNER`, `ADMIN`, `OPERATOR`, and `VIEWER`.
5. **What is a Diamond ETL workflow in TaskFlowX?**
   A 5-node DAG (`generate_data -> {validate_records, transform_records} -> aggregate_store -> generate_report`) demonstrating fan-out parallelism and join synchronization.
6. **How is TaskFlowX different from Apache Airflow?**
   Airflow uses Python DAG files and Celery/Kubernetes Executors; TaskFlowX stores versioned JSON DAGs in PostgreSQL, uses a React Flow visual builder, and dispatches allowlisted tasks via a transactional outbox and RabbitMQ.
7. **What are the main runtime services in TaskFlowX?**
   `api` (FastAPI), `scheduler` (cron + lease sweeper), `dispatcher` (outbox-to-RabbitMQ), `event-relay` (events-to-Redis), `worker` (1..N task executors), `frontend` (React + Nginx), plus PostgreSQL, RabbitMQ, and Redis.
8. **Is TaskFlowX production-ready today?**
   It is portfolio-ready and verified on Docker Compose and local Kubernetes, while **public production deployment is blocked** by 4 CRITICAL upstream `nginx 1.30.6-r1` CVEs in `taskflowx-frontend:latest` and unverified HPA/KEDA runtime autoscaling.
9. **What is your proudest debugging fix in this project?**
   Fixing the 50-connection WebSocket `1008` drop (`23/50 -> 50/50`) by tracing `WsTicketStore.consume()` failures to a `max_connections=16` Redis pool cap in `backend/app/main.py`.
10. **What test coverage and benchmarks did you measure?**
    74 backend tests (82% statement / 62% branch coverage), 18 frontend tests (69.89% line coverage), 84.68 req/s API throughput (320 ms p95) at 50 users in Docker Compose, and 50/50 WebSocket connections.

---

## Python and Asyncio (11–20)

11. **Why Python 3.12 with `asyncio` for the control plane?**
    FastAPI, `psycopg` async, `redis.asyncio`, and `aio-pika` allow high-concurrency I/O (HTTP, DB queries, AMQP, WebSockets) on a single event loop without thread-per-connection overhead.
12. **What Windows asyncio issue did you hit early on, and how did you solve it?**
    `psycopg` async is incompatible with Windows' default `ProactorEventLoop`. We added a platform-aware event-loop factory (`backend/app/core/event_loop.py`) using `SelectorEventLoop` on Windows.
13. **How do you prevent blocking the event loop in `worker`?**
    CPU/blocking work runs inside bounded executors while heartbeats and RabbitMQ consumption stay non-blocking async coroutines.
14. **How does the FastAPI `lifespan` context manager help resource safety?**
    It initializes and cleanly closes the SQLAlchemy engine, Redis connection pool, and WebSocket Pub/Sub listener on startup/shutdown (`backend/app/main.py`).
15. **How do you enforce type safety in Python?**
    Strict `mypy app` across 63 source files (`0` issues) combined with Pydantic v2 models and SQLAlchemy 2.0 `Mapped[...]` annotations.
16. **How do you structure internal health servers in background services?**
    `scheduler`, `dispatcher`, `event-relay`, and `worker` expose lightweight `/health/live` and `/metrics` endpoints using asyncio/HTTP servers on internal container ports (`8001`–`8004`).
17. **What is `asyncio.Queue` backpressure in `ws.py`?**
    Each WebSocket connection has a bounded `asyncio.Queue(maxsize=ws_queue_maxsize)` so a slow browser client cannot grow server memory unboundedly; full queues disconnect the slow client cleanly.
18. **How does `sanitize_payload()` prevent secret leakage?**
    It recursively redacts keys matching sensitive patterns (`password`, `token`, `secret`, `api_key`, etc.) before logging or persisting payloads, verified with Hypothesis property tests.
19. **Why use `uv` and `requirements.lock` with hashes?**
    `uv.lock` guarantees deterministic local installs, and `--require-hashes -r requirements.lock` in `backend/Dockerfile` ensures supply-chain integrity inside Docker builds.
20. **How do Ruff and Bandit fit into Python quality?**
    `ruff check` + `ruff format --check` enforce style and lint rules across 105 files, while Bandit scans `backend/app` (0 High findings).

---

## FastAPI and REST APIs (21–30)

21. **Walk through a FastAPI request in TaskFlowX.**
    Request -> Request-ID & 1 MiB body-size middleware -> CORS -> JSON access logger & Prometheus metrics -> `AsyncSession` & `get_current_user` DI -> RBAC check -> service layer -> Pydantic response.
22. **How do you prevent oversized payload DoS attacks?**
    A request-body size middleware rejects payloads exceeding `max_request_body_bytes` (1 MiB default) with `HTTP 413`.
23. **How do you handle correlation across logs and responses?**
    Every request gets a UUID `X-Request-ID` header attached to structured JSON logs.
24. **How does `POST /api/v1/workflows/{id}/runs` support idempotency?**
    Clients can pass an `Idempotency-Key` header; PostgreSQL enforces `UniqueConstraint("workspace_id", "idempotency_key")` on `workflow_runs` so retries return the existing run instead of duplicating execution.
25. **Why did `GET /api/v1/runs/{run_id}/attempts` return 500 before Phase 12, and how did you fix it?**
    `TaskAttemptRead` expected `worker_id`, `state`, and `error_summary`, whereas the `TaskAttempt` ORM model stores `worker_instance_id`, `outcome`, and `error_message`. Mapping fields explicitly in `backend/app/api/runs.py` fixed it.
26. **How is rate limiting implemented on auth routes?**
    A Redis sliding-window rate limiter (`backend/app/core/rate_limit.py`) returns `HTTP 429` on bursts, falling back to `InMemoryRateLimiterBackend` if Redis is unavailable.
27. **How does workspace RBAC work in FastAPI?**
    Every workspace-scoped endpoint calls `WorkspaceService.require_permission(session, workspace_id, user_id, Permission.*)` before reading or mutating resources.
28. **How do you prevent cross-tenant data leaks?**
    Notifications filter by `user_id` (returning `404` on mismatch), and runs/analytics/workflows enforce workspace membership (`403` on unauthorized workspace access).
29. **Why separate `/health/live` from `/health/ready`?**
    `/health/live` confirms the Python process is alive without hitting dependencies; `/health/ready` runs bounded concurrent probes against PostgreSQL, RabbitMQ, and Redis (returning `503` if required DB/broker fail).
30. **What happens if Redis goes down while PostgreSQL and RabbitMQ are up?**
    `/health/ready` reports degraded `200` (Redis is optional for core API readiness), and auth rate limiting falls back to in-memory tracking.

---

## PostgreSQL and SQLAlchemy (31–40)

31. **How many tables does TaskFlowX use and how are migrations managed?**
    24 tables managed across 6 Alembic migrations from `9a091071fb7a` (Phase 04) to `5edb2c852910` (Phase 10).
32. **Why `FOR UPDATE SKIP LOCKED` in `OutboxDispatcher`?**
    Multiple dispatchers can poll `outbox_messages` concurrently without blocking each other or claiming the same `PENDING` row twice.
    *(Roman Hindi: `SKIP LOCKED` ka matlab hai jo row ek dispatcher ne lock ki hai, dusra dispatcher usse skip karke aage badh jayega — zero double dispatch!)*
33. **How do you prevent duplicate cron runs if two schedulers tick at once?**
    `workflow_runs` has a unique constraint on `(schedule_id, scheduled_for)`, so only one scheduler's insert succeeds.
34. **What unique constraints protect `task_attempts`?**
    `UniqueConstraint("task_run_id", "attempt_number")` and `UniqueConstraint("fence_token")`.
35. **How did you optimize historical analytics beyond 200 workflow runs?**
    Migration `5edb2c852910` added composite indexes and moved aggregation to server-side SQL queries instead of slicing the latest 200 runs in Python.
36. **What caused the "Duplicate ORM model definition" bug in Phase 10?**
    `Notification` was defined twice across model modules, causing SQLAlchemy mapper conflicts until the duplicate definition was removed and registered cleanly.
37. **Why store `execution_events` in PostgreSQL instead of only Redis?**
    Redis Pub/Sub is fire-and-forget. Storing events in PostgreSQL gives each run a monotonic sequence number for durable replay on WebSocket reconnect.
38. **How are JSON payloads stored in PostgreSQL?**
    Using PostgreSQL `JSONB` columns for `dag_definition`, `trigger_payload`, `result_payload`, and `error_details`.
39. **How do you verify backups are actually restorable?**
    `scripts/backup_restore_verify.ps1` (Compose) and `scripts/k8s_backup.ps1` + `scripts/k8s_restore_test.ps1` (Kubernetes) dump with `pg_dump` and restore into a disposable database, verifying all 24 tables and `alembic_version = 5edb2c852910`.
40. **Why use `pool_pre_ping` / bounded async pools in SQLAlchemy?**
    To detect dropped TCP connections after DB restarts and prevent exhausting PostgreSQL `max_connections`.

---

## Distributed Systems and DAG Scheduling (41–55)

41. **How does DAG cycle detection work?**
    Kahn's topological sort computes `in_degree` for every node, seeds a queue with `in_degree == 0`, and pops nodes while decrementing downstream degrees. If visited nodes != total nodes, a cycle exists ($O(V+E)$).
42. **What else does DAG validation check?**
    Duplicate `node_key`s, missing upstream/downstream references, self-loops, and valid allowlisted `task_type`s.
43. **How are parallel branches scheduled in a Diamond DAG?**
    When `generate_data` commits `SUCCEEDED`, both `validate_records` and `transform_records` have all upstream dependencies satisfied, so both transition to `QUEUED` in the same transaction and run concurrently on different workers.
44. **How does a join node (`aggregate_store`) wait for both branches?**
    When `validate_records` finishes, the evaluator checks `aggregate_store`'s upstream tasks; since `transform_records` is still `RUNNING`, it waits. Whichever branch finishes second triggers `aggregate_store`.
45. **Why immutable `WorkflowVersion`s?**
    Editing a workflow draft does not mutate in-flight `WorkflowRun`s, which stay pinned to the `workflow_version_id` active when they started.
46. **Explain the Transactional Outbox pattern in simple terms.**
    Instead of updating the DB and calling RabbitMQ in two separate steps (where one can fail), we write the "message to send" into an `outbox_messages` table inside the *same* DB transaction, and a background dispatcher forwards it to RabbitMQ.
    *(Roman Hindi: Ek hi DB transaction mein task state aur outbox message dono save hote hain — isse half-done state kabhi nahi banti.)*
47. **What is an execution lease?**
    A time-limited lock (`lease_expires_at`) on a `TaskAttempt` renewed by worker heartbeats. If the worker dies, the lease expires and the scheduler recovers the task.
48. **What is a fencing token, and why isn't a lease alone enough?**
    Suppose Worker-1 freezes (GC pause/network partition), its lease expires, and Worker-2 starts Attempt #2. If Worker-1 wakes up and tries to write `SUCCEEDED`, its old `fence_token` (`F1`) fails `WHERE fence_token = F2`, preventing stale corruption.
    *(Roman Hindi: Lease batata hai worker zinda hai ya nahi; fencing token purane zombie worker ko naye attempt ka result overwrite karne se rokta hai.)*
49. **Walk through what happened when you killed a worker pod in Kubernetes.**
    Triggered run `19621d19...`, deleted `taskflowx-worker-65cbc8d576-2z4tf` mid-run; Kubernetes recreated the pod, the scheduler detected the expired lease, re-queued Attempt #2, and the workflow finished `SUCCEEDED` in `3.85s`.
50. **How do cron misfire policies work?**
    `SKIP` advances past missed ticks; `FIRE_ONCE` triggers a single catch-up run; `CATCH_UP` schedules missed intervals up to configured bounds.
51. **What happens when a task fails transiently vs. permanently?**
    If `attempt_count < max_retries`, it enters `RETRY_WAIT` with exponential backoff + jitter; once retries are exhausted (or on non-retryable error), it transitions to `FAILED` and creates a `Notification`.
52. **What happens to downstream nodes when an upstream node fails?**
    Downstream dependent tasks transition to `SKIPPED` rather than hanging forever in `PENDING`.
53. **Can TaskFlowX guarantee exactly-once external side effects?**
    No — delivery is at-least-once. DB state is fenced, while external API/storage side effects inside tasks must use idempotency keys.
54. **Why didn't 3 workers run 3x faster than 1 worker in `worker_scaling.json`?**
    For 18 tiny ~25ms demo tasks, scheduler/outbox polling intervals (~5s total) dominate execution time (`4.84s` vs `4.94s`). Parallel speedup appears when task duration exceeds polling overhead.
55. **How does priority propagation work?**
    Nodes carry `HIGH`/`NORMAL`/`LOW` priority mapped to RabbitMQ's `x-max-priority` (`0–9`) so urgent tasks jump ahead of low-priority backlog.

---

## RabbitMQ and Message Queues (56–65)

56. **Why RabbitMQ instead of Redis Lists for task queuing?**
    RabbitMQ provides durable queues, publisher confirms, manual consumer ACKs, priority queues, and dead-letter exchanges (`taskflowx.dlx`).
57. **Explain TaskFlowX's RabbitMQ topology.**
    `taskflowx.tasks` direct/priority exchange routes work to worker queues; rejected/unrecoverable messages route to `taskflowx.dlx` (Dead-Letter Exchange).
58. **Why manual ACKs instead of `auto_ack=True`?**
    With `auto_ack=True`, a worker crashing 10ms after receiving a message loses it until lease expiry; manual `basic_ack` happens only after durable handling.
59. **What happens if RabbitMQ delivers the same message twice?**
    The worker checks attempt state and `fence_token` in PostgreSQL; duplicate delivery of an already-completed or fenced attempt is safely ignored.
60. **What is the difference between a retry and a Dead-Letter Queue (DLQ)?**
    Bounded retries re-queue via the outbox with backoff; poison/malformed messages that fail broker-level consumption land in the DLQ for operator inspection without blocking healthy tasks.
61. **Why inspect the DLQ rather than blindly replaying all messages?**
    Blind replay can re-trigger poison payloads or duplicate non-idempotent side effects; operators inspect root cause first.
62. **How does `OutboxDispatcher` handle RabbitMQ outages?**
    Messages stay `PENDING` in PostgreSQL; once RabbitMQ recovers, the dispatcher resumes publishing without losing runs.
63. **How do you monitor RabbitMQ in TaskFlowX?**
    Through Prometheus RabbitMQ metrics, Grafana dashboards, Alertmanager rules, and the frontend **Message Queues** page.
64. **What library does Python use to talk to RabbitMQ?**
    `aio-pika` for async AMQP 0-9-1 connections, channels, and consumer loops.
65. **How is prefetch (`QoS`) used on workers?**
    Bounded `prefetch_count` prevents one worker from hoarding hundreds of queued tasks while sibling workers sit idle.

---

## Redis and WebSockets (66–75)

66. **What three roles does Redis play in TaskFlowX?**
    1) Auth sliding-window rate limiting, 2) One-time WebSocket tickets (`WsTicketStore`), 3) Live `execution_events` Pub/Sub fan-out.
67. **Why use one-time Redis tickets instead of `?token=<JWT>` on WebSockets?**
    Query parameters appear in browser history, proxy logs, and Nginx access logs. Exchanging the Bearer JWT for a short-lived opaque ticket via `POST /api/v1/ws/ticket` keeps JWTs out of URLs.
68. **Explain the 50-connection WebSocket `1008` bug you fixed in Phase 11.**
    `redis_client` in `backend/app/main.py` had `max_connections=16`. Opening 25–50 concurrent WebSocket Pub/Sub subscribers exhausted the pool, causing `WsTicketStore.consume()` to fail and fall back to empty `_mem`, closing sockets with `1008 Invalid or expired ticket`. Raising `max_connections=max(64, config.ws_max_connections + 32)` fixed it to `50/50`.
69. **How does WebSocket sequence replay work on reconnect?**
    The client sends `last_seq`; the server queries `execution_events WHERE seq > last_seq` from PostgreSQL, sends missed events in order, and then switches to live Redis Pub/Sub messages.
70. **What prevents duplicate events during the replay-to-live handoff?**
    Tracking the highest replayed `seq_id` and deduplicating any Pub/Sub event with `seq_id <= last_sent_seq`.
71. **Why did Phase 10 see `23/50` WS connections before the `ws.py` fix?**
    `_replay_missing()` previously overflowed `ws_queue_maxsize` during burst replay; adjusting replay/queue handling fixed that, and Phase 11's Redis pool fix resolved the remaining `1008` ticket failures.
72. **What happens if Redis crashes?**
    Core workflow execution (PostgreSQL + RabbitMQ) continues working; rate limiting falls back to `InMemoryRateLimiterBackend`, and WebSocket clients can still poll REST endpoints or replay from PostgreSQL once Redis returns.
73. **Why did `ws_load_test.py` show `1051.97 ms` p95 connect latency at 50 connections?**
    Each of the 50 concurrent clients performs ticket creation + WS handshake + initial replay simultaneously against a single API container.
74. **How are WebSocket subscriptions authorized?**
    `WsTicketStore` binds the ticket to `user_id` and `workspace_id`/`run_id`, verifying workspace `RUNS_READ` permission before issuing the ticket.
75. **How does `EventRelay` know which events it already published?**
    It persists progress in the `stream_cursors` table in PostgreSQL.

---

## React and TypeScript (76–80)

76. **Why React Flow + Dagre for the Workflow Builder?**
    React Flow (`@xyflow/react`) gives interactive nodes, handles, pan/zoom, and edge wiring, while Dagre computes clean left-to-right topological coordinates with one click (**Auto Layout**).
77. **How do you separate server state from UI state?**
    TanStack Query manages cached/polled API data (`workflows`, `runs`, `analytics`), while Zustand manages auth memory state, active workspace, theme, and transient UI state.
78. **How do you prevent XSS in `LiveLogViewer.tsx`?**
    Log lines are rendered strictly as React plain text nodes (never `dangerouslySetInnerHTML`) inside a virtualized list (`@tanstack/react-virtual`).
79. **How is the access token stored on the frontend?**
    In memory only (`Zustand` store). On page reload, the app calls `POST /api/v1/auth/refresh` using the `HttpOnly` cookie to restore the session.
80. **How did you verify frontend accessibility?**
    With Playwright + `@axe-core/playwright` (`e2e/a11y.spec.ts`), passing with 0 serious or critical violations across 5 tested pages.

---

## Docker and Kubernetes (81–90)

81. **How did you optimize Docker image sizes?**
    Multi-stage builds: `backend/Dockerfile` (`python:3.12-slim`, **306 MB**) copies only `/opt/venv` and app code; `frontend/Dockerfile` (`node:24-alpine` -> `nginxinc/nginx-unprivileged:stable-alpine`, **92.2 MB**) serves static `dist/` assets.
82. **Why run containers as non-root (`UID 10001` / `UID 101`)?**
    Limits blast radius if an application vulnerability is exploited inside a container.
83. **How did you fix the `api could not be resolved` Nginx 502 error in Kubernetes?**
    Docker Compose uses Docker's `127.0.0.11` DNS; Kubernetes uses CoreDNS `10.96.0.10`. Mounting a Helm ConfigMap with `resolver 10.96.0.10 valid=10s ipv6=off;` and `set $api_upstream http://api.{{ .Release.Namespace }}.svc.cluster.local:{{ .Values.api.port }};` fixed it.
84. **Why did the Helm Alembic migration job deadlock as a `pre-install` hook?**
    When `localDependencies.enabled=true`, `postgres-0` is a StatefulSet created *by the same Helm release*, so a `pre-install` hook runs before `postgres` exists! Switching the hook to `post-install,post-upgrade` when `localDependencies.enabled` is true resolved it cleanly.
85. **Why did `taskflowx-rabbitmq-0` initially fail readiness in Kubernetes?**
    RabbitMQ's Erlang VM takes ~15s to boot; adding `initialDelaySeconds: 15` to `readinessProbe` in `stateful-deps.yaml` stabilized startup.
86. **What happened when you ran Trivy on your Docker images?**
    Initial `taskflowx-frontend:latest` had `5 CRITICAL, 23 HIGH` CVEs. Adding `apk update && apk upgrade --no-cache` cut total findings from `101` to `10` (`4 CRITICAL, 2 HIGH, 4 MEDIUM, 0 LOW`).
87. **Why is public production still blocked after patching?**
    The remaining 4 CRITICAL CVEs are in `nginx 1.30.6-r1` (`1.30.7-r0` fix), which isn't upgradable via Alpine `apk` until `nginxinc/nginx-unprivileged` publishes a `1.30.7` base image.
88. **Why is HPA/KEDA marked `NOT RUN` in Kubernetes?**
    Local Docker Desktop Kubernetes doesn't ship `metrics-server` (`kubectl top nodes` fails) or KEDA CRDs; the templates pass `helm lint`, while runtime scaling requires a cluster with those controllers.
89. **How does `docker-build.yml` and `deploy.yml` fit into CI/CD?**
    `ci.yml` runs lint/types/tests/security; `docker-build.yml` builds/scans images; `deploy.yml` runs Helm lint/rollout (syntax-validated locally; remote GitHub execution `NOT RUN`).
90. **What was the `-e .` bug in `requirements.lock`?**
    An editable local install path broke isolated Docker builds until regenerated cleanly with `uv` without `-e .`.

---

## Testing, Security and Performance (91–100)

91. **What types of tests exist in TaskFlowX?**
    Unit tests, Hypothesis property-based tests, PostgreSQL/RabbitMQ/Redis integration tests, Vitest component/store tests, Playwright E2E, `axe-core` accessibility tests, Locust HTTP load tests, and async WebSocket load tests.
92. **Why did Bandit report 4 Medium (`B104`) findings and are they a risk?**
    Background workers bind internal health/metrics servers to `0.0.0.0:8001–8004` inside containers so Docker/K8s probes can reach them; none of those ports are exposed publicly.
93. **How do you prevent secret leaks in Git?**
    `.gitignore` excludes `.env`, `.venv`, `node_modules`, and backups, and `gitleaks` scanned both the working tree and Git history with `0` leaks.
94. **Why did Docker Compose achieve higher throughput (`84.68 req/s`, `320 ms` p95) than host Uvicorn (`50.53 req/s`, `860 ms` p95)?**
    The containerized API avoided Windows host-loopback/Docker-Desktop NAT overhead per DB/Redis round-trip.
95. **What is the difference between statement coverage (82%) and branch coverage (62%)?**
    Statement coverage counts executed lines; branch coverage checks whether both `if`/`else` outcomes were tested. Entrypoint loops (`__main__.py`, `worker/main.py`) account for most uncovered lines.
96. **How did you fix the `task.retry_scheduled` lifecycle event bug in Phase 10?**
    Corrected the event type string so retry scheduling events matched the schema and WebSocket consumers consistently.
97. **How does `Settings.validate_production_security()` protect deployments?**
    It refuses startup in `production` mode if default dev JWT secrets or `cookie_secure=False` are configured.
98. **What happens if a user tries to run an arbitrary Python function via the API?**
    Rejected — `TaskExecutor` only invokes functions registered in `backend/app/worker/registry.py`.
99. **How did you test accessibility?**
    `frontend/e2e/a11y.spec.ts` runs `axe-core` across 5 pages in Playwright (`0` serious/critical violations).
100. **If you had another week on TaskFlowX, what would you do first?**
     Upgrade the frontend base image once `nginx 1.30.7-r0` is available, deploy `metrics-server` + KEDA on a staging cluster to verify autoscaling, and raise backend/frontend test coverage past 85%/80%.
