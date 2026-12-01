# TaskFlowX — Portfolio Project Description

## Project Title
**TaskFlowX — Distributed DAG Task Scheduling & Workflow Automation Platform**

## Short Description
A full-stack, distributed workflow orchestration platform built with FastAPI, PostgreSQL, RabbitMQ, Redis, React Flow, Docker, and Kubernetes — featuring transactional outbox dispatch, lease-fenced worker crash recovery, and real-time WebSocket monitoring.

## Detailed Description
TaskFlowX is a personal software engineering project inspired by Apache Airflow, n8n, Linear, and Grafana. It enables users to visually design Directed Acyclic Graph (DAG) workflows, validate dependencies, schedule recurring cron jobs, execute allowlisted Python tasks across distributed workers, and observe live execution progress, timelines, logs, and analytics in real time.

## Problem Statement
Executing multi-step workflows inside synchronous web APIs breaks under long-running tasks, worker crashes, or partial failures. Naive message-queue setups also suffer from dual-write inconsistencies (committing to a database without publishing to a broker) and stale overwrites when a crashed worker resumes after a retry has already started.

## Solution
TaskFlowX establishes PostgreSQL as the authoritative state store and decouples orchestration from execution using the **Transactional Outbox** pattern, **RabbitMQ priority/DLX queues**, **time-bounded execution leases**, **UUID fencing tokens**, and **durable sequence-numbered execution events** streamed over Redis Pub/Sub and ticket-authenticated WebSockets.

## Main Features
- Visual React Flow DAG builder with Dagre auto-layout and $O(V+E)$ cycle validation.
- Immutable workflow versioning, manual/API idempotency keys, and cron scheduling with misfire policies.
- Transactional outbox dispatcher (`FOR UPDATE SKIP LOCKED`) and distributed Python workers.
- Bounded exponential-backoff retries, execution leases, fencing tokens, and mid-run crash recovery.
- Real-time WebSocket DAG updates, Gantt timeline, virtualized XSS-safe logs, and sequence replay.
- JWT + rotating refresh sessions, workspace RBAC (`OWNER`/`ADMIN`/`OPERATOR`/`VIEWER`), audit logs, and persistent notifications.
- Server-side historical analytics, Prometheus/Grafana/Loki observability, Docker Compose, and Helm/Kubernetes deployment.

## Technology Stack
- **Backend**: Python 3.12, FastAPI, SQLAlchemy 2.0 (async `psycopg`), Alembic, Pydantic v2, `croniter`, `aio-pika`
- **Data & Messaging**: PostgreSQL 17, RabbitMQ 4, Redis 8
- **Frontend**: React 19, TypeScript, Vite, Tailwind CSS, React Flow (`@xyflow/react`), TanStack Query, Zustand, Recharts
- **DevOps & Observability**: Docker, Docker Compose, Kubernetes, Helm v4, GitHub Actions, Prometheus, Grafana, Alertmanager, Loki, Alloy
- **Testing & Security**: Pytest, Hypothesis, Ruff, strict mypy, Vitest, Playwright, `axe-core`, Locust, Bandit, Trivy, Gitleaks

## Architecture & Engineering Decisions
See [FINAL_SYSTEM_ARCHITECTURE.md](FINAL_SYSTEM_ARCHITECTURE.md) and [ARCHITECTURE_DECISIONS.md](ARCHITECTURE_DECISIONS.md).

## Technical Challenges Solved
1. **Redis Connection Pool Exhaustion under WebSocket Load**: Increased `redis_client` pool sizing in `backend/app/main.py`, raising 50-connection WebSocket load success from `23/50` to `50/50`.
2. **Kubernetes Nginx Upstream Resolution**: Configured CoreDNS `resolver 10.96.0.10` with dynamic `$api_upstream` variables so the frontend pod resolves `api.taskflowx.svc.cluster.local` cleanly across restarts.
3. **Helm Migration Hook Ordering**: Switched the Alembic migration job to `post-install,post-upgrade` when in-cluster StatefulSets are enabled, avoiding pre-install deadlocks against PostgreSQL.

## Measured Results (Local Environment)
- **74** backend tests passing (82% statement / 62% branch coverage); **18** frontend tests passing (69.89% line coverage).
- **84.68 req/s** API throughput (`320 ms` p95, `0%` failures) in a short 50-user Docker Compose Locust burst.
- **50/50** concurrent WebSocket connections (`1051.97 ms` p95 connect latency).
- **3.85s** Kubernetes pod-kill recovery and **4.23s** Docker Compose worker-kill recovery.

## Screenshots
See `docs/screenshots/` for 21 captured UI screenshots across auth, DAG builder, live execution, schedules, workers, queues, analytics, audit logs, notifications, and dark/light themes.

## Links
- **GitHub Repository**: `https://github.com/developershubham01/TaskFlowX`
- **Demo Video**: *Placeholder — record using [DEMO_VIDEO_SCRIPT.md](DEMO_VIDEO_SCRIPT.md)*
