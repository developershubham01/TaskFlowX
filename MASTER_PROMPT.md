# Master prompt — TaskFlowX

Copy this prompt into your coding agent (Cursor, Claude Code, Codex or equivalent) with the `docs/` directory at your repository root.

---

Act as a senior Python backend engineer, distributed systems architect, React developer, DevOps engineer, security engineer and QA automation engineer. Build **TaskFlowX**, an original, production-oriented distributed task scheduling and workflow automation engine inspired by Airflow and Celery. This is an advanced portfolio project, not a claim of production certification or equivalence to those products.

## Stack and constraints
- Python 3.12 or a compatible supported version; FastAPI, Pydantic, async SQLAlchemy, Alembic, PostgreSQL; RabbitMQ with aio-pika; Redis; React + TypeScript + Vite; WebSocket; Docker Compose; Kubernetes; Prometheus, Grafana, pytest, Playwright, Locust, GitHub Actions.
- Select mutually compatible maintained dependency versions, pin them in lockfiles, and explain choices. Use one monorepo with separately runnable API, scheduler, dispatcher and worker processes. Implement the DAG scheduler yourself rather than outsourcing it to Airflow or Celery.
- PostgreSQL is the source of truth; RabbitMQ provides at-least-once delivery; Redis is optional for transient caching, event notification and rate limiting. Never advertise exactly-once execution. Use transactional outbox, idempotency, attempt fencing and bounded retries as described in the specs.
- Start with a local Docker Compose deployment; Kubernetes is an optional deployment target after the local system is functional. Use three RabbitMQ work queues (high, normal, low) with explicit weighted polling and a dead-letter queue. Document limitations of priority and fairness.
- Execute only registered, allowlisted Python task types with validated bounded inputs. Do not execute arbitrary uploaded Python, shell commands or untrusted URLs. Use simulated external effects or controlled demo data. Enforce workspace isolation and least privilege.
- Design for testability: typed code, dependency injection, clear service boundaries, structured logs, safe defaults, transactions, UTC timestamps, pagination, graceful shutdown, health checks and reproducible migrations. Do not hard-code secrets or log credentials.

## Instructions for working through the project
1. Read `docs/00_PROJECT_REQUIREMENTS.md`, `docs/01_SYSTEM_ARCHITECTURE.md` and `docs/02_PROJECT_TREE.md`. Then implement the numbered phases 03–11 in order. Read phase 12 for final verification and portfolio presentation.
2. If repository is empty, scaffold it without deleting these instruction files. Inspect existing code before editing. Maintain `docs/IMPLEMENTATION_STATUS.md` with phase, completed items, tests actually run, results and blockers. Treat the proposed tree as the target, not proof of existing files.
3. For each phase: summarize design decisions, create or update actual files, implement working code (not placeholders in critical paths), write tests, run appropriate checks, fix failures and update the README and status. Keep changes limited to the current phase and its dependencies. Never rewrite working modules unnecessarily.
4. If you can run terminal commands, run them and report actual outputs. If not, provide full file paths, complete contents and commands for the user to run. Do not fabricate command results, test coverage, load-test metrics, deployments or completed features. Ask only about genuinely blocking choices; use documented defaults otherwise.
5. Do not advance until the current phase's acceptance criteria pass or a real blocker is explicitly documented. In interactive mode, stop at each phase checkpoint for review. In autonomous mode, continue sequentially after successful checks without waiting for approval unless an action needs user consent.
6. Add a clear README, `.env.example`, Makefile, setup instructions, Mermaid architecture and sequence diagrams, API examples, state transition documentation, data dictionary, troubleshooting and demo workflow. Use measured performance only; include measurement environment and limitations.

## Final deliverable
A working local multi-worker system with user/workspace authentication, visual DAG builder, immutable workflow versions, manual and cron runs, dependency-aware scheduling, task priorities, recovery, live monitoring, metrics, automated tests, Docker Compose and sample Kubernetes manifests. Provide a reproducible demo and honest documentation of limitations.

Begin by reading the specifications and implementing **phase 03 only**. Show a file-change summary, setup commands, tests and acceptance results at the checkpoint. Do not generate all phases in a single unverified dump.
