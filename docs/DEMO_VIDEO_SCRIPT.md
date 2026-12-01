# TaskFlowX — 5-Minute Demonstration Video Script

*(Note: This is a production-ready recording script. No video file has been recorded in this repository.)*

## Recording Setup
- **Resolution**: `1920x1080` at 60 FPS, browser zoom 100%, dark mode enabled.
- **Prerequisites**: Run `docker compose up -d --wait --scale worker=3` and verify `http://127.0.0.1:5173`. Keep a PowerShell terminal ready for worker kill and Kubernetes commands.

---

## Timeline & Narration

### 00:00–00:30 — Introduction and Problem Statement
- **Screen**: Show `README.md` banner and Overview Dashboard (`http://127.0.0.1:5173/overview`).
- **Narration**:
  > "Hi, I'm Shubham, and this is TaskFlowX — a distributed DAG task scheduling and workflow automation platform I built using FastAPI, PostgreSQL, RabbitMQ, Redis, React, and Kubernetes. In distributed pipelines, running tasks directly inside API handlers fails under load or crashes. TaskFlowX separates workflow orchestration from execution so multi-step dependencies, retries, and crash recovery are durable and observable in real time."

### 00:30–01:00 — System Architecture
- **Screen**: Display the Component Architecture diagram in `docs/FINAL_SYSTEM_ARCHITECTURE.md`.
- **Narration**:
  > "PostgreSQL 17 acts as the single source of truth across 24 tables. When a workflow starts, FastAPI writes the run, root tasks, and outbox rows in one ACID transaction. An Outbox Dispatcher claims messages with `FOR UPDATE SKIP LOCKED` and publishes them to RabbitMQ priority queues. Distributed Python workers acquire time-bounded leases and UUID fencing tokens before executing allowlisted tasks."

### 01:00–02:00 — Visual Workflow Creation
- **Screen**: Open **Workflow Builder**, add the 5 diamond ETL nodes (`generate_records`, `validate_records`, `transform_records`, `aggregate_store`, `generate_report`), wire edges, click **Auto Layout**, **Save Draft**, and **Publish**.
- **Narration**:
  > "In the React Flow DAG builder, we wire a five-node diamond ETL pipeline. Clicking Auto Layout runs Dagre positioning, and saving validates the graph on the backend using Kahn's $O(V+E)$ topological sort to reject cycles or invalid edges. Publishing creates an immutable workflow version ready for execution."

### 02:00–03:00 — Distributed Execution & Live Monitoring
- **Screen**: Click **Run**; watch nodes turn blue (`RUNNING`) and green (`SUCCEEDED`) in real time, then switch to **Timeline** and **Live Logs**.
- **Narration**:
  > "Once triggered, the dispatcher sends tasks to RabbitMQ, and our three worker replicas pick up `validate_records` and `transform_records` in parallel. Domain mutations write durable `execution_events`, which the Event Relay fans out over Redis Pub/Sub to authenticated WebSocket subscribers. Here we can inspect actual parallel overlap on the timeline and XSS-safe live logs."

### 03:00–03:40 — Retry & Worker Crash Recovery
- **Screen**: Terminal running `scripts/demo_worker_recovery.py` (or `kubectl delete pod` on a worker mid-run), then Run Detail showing Attempt #1 `TIMED_OUT` and Attempt #2 `SUCCEEDED`.
- **Narration**:
  > "What happens if a worker crashes mid-task? Let's kill a live worker mid-run. When its lease expires, the scheduler's lease sweeper marks Attempt 1 timed out and schedules Attempt 2 with a new fencing token. A healthy worker completes the job, and any late write from the crashed worker is rejected by the database fence."

### 03:40–04:20 — Analytics & Observability
- **Screen**: Show **Analytics**, **Workers**, **Message Queues**, and **Audit Logs** pages.
- **Narration**:
  > "Beyond live runs, TaskFlowX provides server-side historical analytics across more than 200 runs, worker heartbeat monitoring, RabbitMQ queue depth inspection, persistent user notifications, and workspace-scoped audit logs, backed by Prometheus, Grafana, Alertmanager, and Loki."

### 04:20–04:50 — Kubernetes Deployment
- **Screen**: Terminal showing `helm list -n taskflowx` and `kubectl get pods,pvc,jobs -n taskflowx`.
- **Narration**:
  > "The entire stack is packaged as a Helm chart and verified on local Docker Desktop Kubernetes, including StatefulSets for PostgreSQL, RabbitMQ, and Redis, an Alembic migration job, CoreDNS-backed Nginx proxying, worker scaling, and PostgreSQL backup and restore."

### 04:50–05:00 — Conclusion
- **Screen**: Overview Dashboard / GitHub repository URL.
- **Narration**:
  > "TaskFlowX passes 74 backend tests, 18 frontend tests, Playwright E2E, and 50 concurrent WebSocket connections. Thanks for watching — links to the code and architecture docs are in the description."
