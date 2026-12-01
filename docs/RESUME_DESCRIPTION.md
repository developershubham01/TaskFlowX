# TaskFlowX — Resume Descriptions (ATS-Friendly)

*All bullets describe TaskFlowX accurately as a personal software engineering project based strictly on verified features and measurements.*

---

## 1. Two-Bullet Short Resume Description
- **TaskFlowX — Distributed DAG Workflow Platform** *(Python, FastAPI, PostgreSQL, RabbitMQ, Redis, React, Kubernetes)*
  - Engineered a distributed DAG workflow orchestrator with Kahn's $O(V+E)$ topological scheduler, transactional outbox dispatch to RabbitMQ priority queues, lease-fenced Python workers, and crash recovery.
  - Built a React Flow visual DAG builder and real-time WebSocket monitoring UI with durable event replay, achieving 84.68 req/s API throughput (320 ms p95) and 50/50 concurrent WebSocket connections in local benchmarks.

## 2. Three-Bullet ATS-Friendly Description
- **TaskFlowX — Distributed Task Scheduling & Workflow Automation Platform** *(Personal Project)*
  - Architected an event-driven workflow engine in Python and FastAPI backed by PostgreSQL (24 tables, Alembic), RabbitMQ priority/DLX exchanges, and Redis Pub/Sub with JWT refresh-token rotation and workspace RBAC.
  - Implemented transactional outbox messaging (`FOR UPDATE SKIP LOCKED`), execution leases, UUID fencing tokens, and exponential-backoff retries to recover from mid-run worker crashes without duplicate active commits.
  - Containerized all services with Docker Compose (19 containers) and Helm/Kubernetes, verified by 74 backend tests (82% statement coverage), 18 frontend tests, Playwright E2E, and PostgreSQL backup/restore tests.

## 3. Five-Bullet Detailed Project Description
- Designed and built **TaskFlowX**, a personal distributed DAG scheduling and workflow automation platform using Python 3.12, FastAPI, SQLAlchemy 2.0, PostgreSQL 17, RabbitMQ 4, Redis 8, and React 19 + TypeScript.
- Implemented an $O(V+E)$ Kahn's algorithm DAG validator/scheduler, cron trigger engine with misfire policies, and workflow versioning with unique idempotency keys and schedule deduplication constraints.
- Eliminated dual-write race conditions using a transactional outbox dispatcher (`FOR UPDATE SKIP LOCKED`) and protected distributed task execution with time-bounded leases, heartbeats, and database fencing tokens.
- Built real-time execution monitoring via Redis Pub/Sub, one-time Redis WebSocket tickets, sequence-based PostgreSQL event replay, and a React Flow DAG builder with Dagre auto-layout, Gantt timeline, and virtualized logs.
- Packaged the platform with multi-stage Dockerfiles, Prometheus/Grafana/Loki observability, GitHub Actions CI/CD, and a Helm chart verified on local Docker Desktop Kubernetes (`74` backend tests, `18` frontend tests, `50/50` WS load test).

## 4. Python Developer-Focused Description
- Built **TaskFlowX**, an asynchronous Python 3.12 workflow orchestration platform using FastAPI, async SQLAlchemy 2.0 (`psycopg`), Pydantic v2, and RabbitMQ (`aio-pika`).
- Implemented custom $O(V+E)$ Kahn's topological DAG scheduling, `croniter`-based scheduling, lease heartbeats, fencing tokens, and an allowlisted Python task executor verified by 74 Pytest/Hypothesis tests and strict `mypy` (`0` issues across 63 files).

## 5. Backend Developer-Focused Description
- Engineered the distributed control and execution plane for **TaskFlowX** (FastAPI, PostgreSQL 17, RabbitMQ 4, Redis 8) across 24 relational tables and 6 Alembic migrations.
- Implemented JWT + rotating `HttpOnly` refresh sessions, workspace RBAC, Redis rate limiting with in-memory fallback, transactional outbox dispatch, crash-safe worker recovery, and ticket-authenticated WebSockets (`84.68 req/s` at 50 users, `50/50` WS connections).

## 6. Full Stack Developer-Focused Description
- Developed **TaskFlowX**, a full-stack workflow automation SaaS application with a FastAPI/PostgreSQL/RabbitMQ/Redis backend and a React 19, TypeScript, Tailwind CSS, React Flow, Zustand, and TanStack Query frontend.
- Built visual DAG editing with Dagre auto-layout, live WebSocket node/log streaming with sequence replay, Recharts analytics, persistent notifications, dark/light themes, and Playwright E2E + `axe-core` accessibility verification.

## 7. DevOps Engineer-Focused Description
- Containerized and orchestrated **TaskFlowX** across a 19-container Docker Compose stack (Prometheus, Grafana, Alertmanager, Loki, Alloy) and a Helm chart deployed on local Docker Desktop Kubernetes (`v1.36.1`).
- Automated K8s deployment, worker scaling, pod-crash recovery verification, and PostgreSQL backup/restore via PowerShell/Helm scripts, and integrated Bandit, `pip-audit`, `npm audit`, Gitleaks, and Trivy scanning into GitHub Actions workflows.
