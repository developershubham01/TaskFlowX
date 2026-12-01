<p align="center">
  <img src="docs/assets/banner.svg" alt="TaskFlowX Banner" width="100%" />
</p>

<p align="center">
  <img src="docs/assets/logo-dark.svg" alt="TaskFlowX Logo" width="240" />
</p>

<h1 align="center">TaskFlowX — Distributed DAG Task Scheduling &amp; Workflow Automation Platform</h1>

<p align="center">
  <strong>Event-driven workflow orchestration with Kahn's topological DAG scheduling, transactional outbox dispatch, lease-fenced Python workers, real-time WebSocket replay, and Kubernetes Helm deployment.</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white" alt="Python 3.12" />
  <img src="https://img.shields.io/badge/FastAPI-Async-009688?logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/PostgreSQL-17-4169E1?logo=postgresql&logoColor=white" alt="PostgreSQL 17" />
  <img src="https://img.shields.io/badge/RabbitMQ-4-FF6600?logo=rabbitmq&logoColor=white" alt="RabbitMQ 4" />
  <img src="https://img.shields.io/badge/Redis-8-DC382D?logo=redis&logoColor=white" alt="Redis 8" />
  <img src="https://img.shields.io/badge/React-19%20%2B%20TypeScript-61DAFB?logo=react&logoColor=black" alt="React 19" />
  <img src="https://img.shields.io/badge/Kubernetes-Local%20Verified-326CE5?logo=kubernetes&logoColor=white" alt="Kubernetes Local Verified" />
  <img src="https://img.shields.io/badge/Public%20Prod-Blocked%20(Nginx%20CVEs)-DC2626" alt="Public Prod Blocked" />
</p>

> **Deployment Status Notice**: Local Docker Compose (`19` containers) and local Docker Desktop Kubernetes (`Helm v4.3.2`, `v1.36.1`) deployments are **verified**. **Public production deployment remains BLOCKED** due to 4 unresolved upstream CRITICAL CVEs in `nginx 1.30.6-r1` inside `taskflowx-frontend:latest` (see [Security Architecture](#security-architecture) and [docs/FINAL_SECURITY_REPORT.md](docs/FINAL_SECURITY_REPORT.md)).

---
##passwords

Admin: admin@taskflowx.local (demo_admin)
Operator: operator@taskflowx.local (demo_operator)
Viewer: viewer@taskflowx.local (demo_viewer)

TaskFlowX-Dev-Only-ChangeMe!


## Table of Contents
- [Problem Statement](#problem-statement)
- [Proposed Solution](#proposed-solution)
- [Key Features](#key-features)
- [Technology Stack](#technology-stack)
- [System Architecture](#system-architecture)
- [Distributed Workflow Execution Architecture](#distributed-workflow-execution-architecture)
- [DAG Execution Example](#dag-execution-example)
- [Application Screenshots](#application-screenshots)
- [Docker Compose Installation](#docker-compose-installation)
- [Local Kubernetes & Helm Deployment](#local-kubernetes--helm-deployment)
- [Environment Configuration & Migrations](#environment-configuration--migrations)
- [Local Development](#local-development)
- [API & WebSocket Documentation](#api--websocket-documentation)
- [Testing & Benchmarks](#testing--benchmarks)
- [Security Architecture](#security-architecture)
- [Known Limitations & Roadmap](#known-limitations--roadmap)
- [Project Structure](#project-structure)
- [License & Author](#license--author)

---

## Problem Statement
Running multi-step data or automation pipelines inside synchronous HTTP request handlers breaks down under long-running tasks, transient network errors, and worker crashes. Naive message-queue designs also suffer from dual-write inconsistencies (committing database state without publishing to the broker) and stale state corruption when a crashed worker resumes after a retry has already started.

## Proposed Solution
TaskFlowX establishes **PostgreSQL 17** as the single source of truth across 24 tables and decouples orchestration from execution using:
1. **Kahn's $O(V+E)$ Topological DAG Validation & Scheduling** with immutable workflow versions.
2. **Transactional Outbox Dispatch** (`FOR UPDATE SKIP LOCKED`) to **RabbitMQ** priority and dead-letter exchanges.
3. **Time-Bounded Execution Leases & UUID Fencing Tokens** so worker crashes trigger safe retries without stale overwrites.
4. **Durable Execution Events + Redis Pub/Sub + Ticket-Authenticated WebSockets** with sequence-based reconnect replay.

## Key Features
- **Visual DAG Builder**: React Flow canvas with Dagre auto-layout, node configuration panel, and cycle validation.
- **Distributed Workers**: Concurrent RabbitMQ consumers running an allowlisted Python task registry with bounded exponential-backoff retries.
- **Cron & Idempotency**: `croniter` scheduling with `SKIP` / `FIRE_ONCE` / `CATCH_UP` misfire policies, `Idempotency-Key` headers, and `(schedule_id, scheduled_for)` deduplication.
- **Real-Time Observability**: Live DAG node transitions, Gantt execution timeline, virtualized XSS-safe log viewer, Prometheus, Grafana, Alertmanager, and Loki/Alloy.
- **Security & Governance**: JWT access tokens (in memory), rotating `HttpOnly` refresh cookies, workspace RBAC (`OWNER`, `ADMIN`, `OPERATOR`, `VIEWER`), audit logs, and persistent notifications.

## Technology Stack
| Layer | Stack |
|---|---|
| **Backend API & Services** | Python 3.12, FastAPI, SQLAlchemy 2.0 (async `psycopg`), Alembic, Pydantic v2, `aio-pika`, `croniter` |
| **Data & Messaging** | PostgreSQL 17, RabbitMQ 4 (`taskflowx.tasks` / `taskflowx.dlx`), Redis 8 |
| **Frontend** | React 19, TypeScript, Vite, Tailwind CSS, `@xyflow/react`, Dagre, TanStack Query, Zustand, Recharts |
| **Infrastructure & Observability** | Docker Compose, Kubernetes, Helm v4, GitHub Actions, Prometheus, Grafana, Alertmanager, Loki, Alloy |
| **Testing & Security** | Pytest, Hypothesis, Ruff, strict `mypy`, Vitest, Playwright, `axe-core`, Locust, Bandit, Trivy, Gitleaks |

---

## System Architecture

```mermaid
flowchart LR
  User["Browser / API Client"] -->|HTTP / WS| Nginx["Nginx SPA Proxy"]
  Nginx -->|/api/v1 & /ws| API["FastAPI Control Plane"]
  API --> PG[("PostgreSQL 17 (24 Tables)")]
  API --> Redis[("Redis 8 (Tickets, Rate Limit, Pub/Sub)")]
  Sched["Scheduler"] --> PG
  Disp["Outbox Dispatcher"] --> PG
  Disp -->|AMQP| RMQ["RabbitMQ 4 (Priority + DLX)"]
  RMQ --> Workers["Distributed Python Workers"]
  Workers --> PG
  Relay["Event Relay"] --> PG
  Relay --> Redis
```

## Distributed Workflow Execution Architecture

```mermaid
sequenceDiagram
  autonumber
  participant API as FastAPI
  participant PG as PostgreSQL
  participant Disp as Outbox Dispatcher
  participant RMQ as RabbitMQ
  participant W as Worker
  participant Red as Redis Pub/Sub

  API->>PG: Insert WorkflowRun + TaskRuns + outbox_messages (1 TX)
  Disp->>PG: Claim PENDING outbox (FOR UPDATE SKIP LOCKED)
  Disp->>RMQ: Publish task message (priority 0-9)
  W->>PG: Create TaskAttempt (lease_expires_at + fence_token)
  W->>W: Execute allowlisted Python task
  W->>PG: Fenced commit (WHERE fence_token = :token) + enqueue downstream
  PG-->>Red: Event Relay publishes execution_events
  Red-->>API: Live WebSocket push to subscribers
```

## DAG Execution Example

```mermaid
flowchart LR
  A["generate_data (HIGH)"] --> B["validate_records (NORMAL)"]
  A --> C["transform_records (NORMAL)"]
  B --> D["aggregate_store (NORMAL)"]
  C --> D
  D --> E["generate_report (LOW)"]
```

Run the reproducible 5-node diamond ETL portfolio demo against a running stack:
```powershell
.\backend\.venv\Scripts\python.exe scripts\demo_portfolio.py --base-url http://127.0.0.1:8000
```
See [examples/portfolio_demo_workflow.json](examples/portfolio_demo_workflow.json) and [docs/DEMO_VIDEO_SCRIPT.md](docs/DEMO_VIDEO_SCRIPT.md).

---

## Application Screenshots

| Overview Dashboard | Visual DAG Builder |
|---|---|
| ![Overview Dashboard](docs/screenshots/main_dashboard.png) | ![Visual DAG Builder](docs/screenshots/workflow_builder.png) |

| Live Execution DAG | Execution Timeline |
|---|---|
| ![Live Execution DAG](docs/screenshots/live_execution_dag.png) | ![Execution Timeline](docs/screenshots/execution_timeline.png) |

| Live Log Viewer | Analytics & Light Mode |
|---|---|
| ![Live Log Viewer](docs/screenshots/live_log_viewer.png) | ![Light Mode](docs/screenshots/light_mode.png) |

All 21 captured screenshots (login, register, task config panel, published/completed workflows, schedules, workers, queues, team, audit logs, notifications, dark/light modes) live in [docs/screenshots/](docs/screenshots/).

---

## Docker Compose Installation

```powershell
# 1. Initialize local environment secrets (.env)
python scripts/init_env.py

# 2. Build and start the full stack with 3 worker replicas
docker compose up -d --build --wait --scale worker=3

# 3. Verify API and Frontend health
python scripts/smoke_test.py --base-url http://127.0.0.1:8000
python scripts/smoke_test.py --base-url http://127.0.0.1:5173
```

- **Frontend UI**: `http://127.0.0.1:5173`
- **FastAPI Docs**: `http://127.0.0.1:8000/docs`

## Local Kubernetes & Helm Deployment

Verified on **Docker Desktop Kubernetes (`v1.36.1`)** with **Helm `v4.3.2`**:

```powershell
# Lint chart across all environment values files
helm lint infrastructure/helm/taskflowx
helm lint infrastructure/helm/taskflowx -f infrastructure/helm/taskflowx/values-development.yaml

# Deploy using automation scripts
./scripts/k8s_build_images.ps1
./scripts/k8s_deploy.ps1
./scripts/k8s_verify.ps1
```

See [docs/KUBERNETES_DEPLOYMENT_RESULTS.md](docs/KUBERNETES_DEPLOYMENT_RESULTS.md) and [docs/HELM_DEPLOYMENT_GUIDE.md](docs/HELM_DEPLOYMENT_GUIDE.md).

## Environment Configuration & Migrations
- Configuration template: [.env.example](.env.example) (copied/initialized to gitignored `.env`).
- Database migrations (Alembic revision `5edb2c852910`, 24 tables):
  ```powershell
  cd backend
  ..\backend\.venv\Scripts\python.exe -m alembic upgrade head
  ```

## Local Development
```powershell
# Start infrastructure dependencies
docker compose up -d --wait postgres rabbitmq redis

# Backend API (port 8001)
cd backend
.\.venv\Scripts\python.exe -m app --port 8001

# Frontend dev server (port 5173)
cd frontend
npm install && npm run dev
```

## API & WebSocket Documentation
- **REST OpenAPI**: Served at `/docs` and documented in [docs/API_REFERENCE.md](docs/API_REFERENCE.md).
- **WebSockets**: Exchange a Bearer JWT for a one-time Redis ticket via `POST /api/v1/ws/ticket`, then connect to `/api/v1/ws/runs/{run_id}?ticket=...&last_seq=...` for durable replay + live events.

---

## Testing & Benchmarks

| Check | Verified Result |
|---|---|
| **Backend Pytest** (`TASKFLOWX_INTEGRATION=1`) | **74 passed** (`82%` statements / `62%` branches) |
| **Backend Lint & Types** | `ruff format --check` (`105` files), `ruff check`, `mypy app` (`63` files, `0` issues) |
| **Frontend Vitest & Build** | **18 passed** (`7` files, `69.89%` lines), `eslint` (`0` errors), `prettier --check`, `vite build` |
| **Playwright E2E & A11y** | Diamond ETL tour (`12.9s`–`18.1s` Docker, `13.9s` K8s) + `axe-core` (`0` serious/critical) |
| **API Burst (50 users, Docker)** | **84.68 req/s**, **320 ms p95**, `0%` failures (`scripts/locustfile.py`) |
| **WebSocket Concurrency** | **50 / 50** connections succeeded (`1051.97 ms` p95 connect, `0` failed) |
| **Crash Recovery** | `4.23s` Docker worker kill recovery; `3.85s` Kubernetes pod delete recovery |

See [docs/FINAL_PERFORMANCE_REPORT.md](docs/FINAL_PERFORMANCE_REPORT.md).

## Security Architecture
- **Bandit**: `0` High findings (`4` Medium `B104` internal container health binds); **pip-audit**: `0` CVEs; **npm audit**: `0` CVEs; **Gitleaks**: `0` leaks; **Trivy Config**: `exit 0`.
- **Container Blocker**: `taskflowx-frontend:latest` reduced from `101` to `10` Trivy findings, but **4 CRITICAL `nginx 1.30.6-r1` CVEs** remain until `nginxinc/nginx-unprivileged:stable-alpine` ships `1.30.7-r0`. Public production deployment is **BLOCKED** until resolved. See [docs/FINAL_SECURITY_REPORT.md](docs/FINAL_SECURITY_REPORT.md).

## Known Limitations & Roadmap
- HPA/KEDA runtime autoscaling and remote GitHub Actions execution are **NOT RUN** locally.
- See [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md) and [docs/FUTURE_ROADMAP.md](docs/FUTURE_ROADMAP.md).

## Project Structure
```text
TaskFlowX/
├── .github/workflows/       # CI, Docker build, and Helm deploy workflows
├── backend/                 # FastAPI, SQLAlchemy 2.0, Alembic, Scheduler, Dispatcher, Workers
├── docs/                    # Architecture, TDD, ADRs, Reports, Career/Interview Docs
│   ├── assets/              # Branding SVGs (logo-dark, logo-light, favicon, banner)
│   └── screenshots/         # 21 Playwright-captured application screenshots
├── examples/                # Sample DAG JSON definitions (incl. portfolio_demo_workflow.json)
├── frontend/                # React 19, TypeScript, Vite, React Flow, Vitest, Playwright
├── infrastructure/          # Helm chart, Prometheus, Grafana, Alertmanager, Loki, Alloy
├── reports/                 # Coverage, load test, benchmark, and security scan artifacts
└── scripts/                 # Demo, backup/restore, load test, and K8s PowerShell scripts
```

## License & Author
- **License**: No open-source license has been formally assigned yet; a license decision is required before redistribution (see [CONTRIBUTING.md](CONTRIBUTING.md)).
- **Author**: Shubham Sharma — [GitHub (`developershubham01/TaskFlowX`)](https://github.com/developershubham01/TaskFlowX)
- **Portfolio & Career Docs**: [docs/PORTFOLIO_DESCRIPTION.md](docs/PORTFOLIO_DESCRIPTION.md) · [docs/RESUME_DESCRIPTION.md](docs/RESUME_DESCRIPTION.md) · [docs/INTERVIEW_QUESTIONS_AND_ANSWERS.md](docs/INTERVIEW_QUESTIONS_AND_ANSWERS.md)
