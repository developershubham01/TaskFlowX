# Changelog

## Phase 12 — Final Documentation, Demo & Release Preparation (2026-12-01)
- Fixed `GET /api/v1/runs/{run_id}/attempts` ORM-to-schema field mapping (`TaskAttemptRead`) in `backend/app/api/runs.py`.
- Added TaskFlowX branding SVGs (`docs/assets/`), 21 Playwright UI screenshots (`docs/screenshots/`), and reproducible portfolio demo (`examples/portfolio_demo_workflow.json`, `scripts/demo_portfolio.py/.ps1`).
- Added comprehensive architecture, TDD, database, ADR, performance, security, resume, portfolio, LinkedIn, system design, and 100-Q&A interview documentation.

## Phase 11 — Kubernetes, Helm & Security Verification (2026-12-01)
- Fixed WebSocket 50-connection `1008` drop by raising `redis_client` `max_connections` in `backend/app/main.py` (`50/50` verified).
- Verified Helm chart (`v4.3.2`) deployment on Docker Desktop Kubernetes (`v1.36.1`), Alembic job, Playwright E2E, pod-kill recovery (`3.85s`), and backup/restore.
- Remediated frontend Alpine OS CVEs (`101 -> 10` total findings); documented 4 remaining upstream CRITICAL `nginx 1.30.6-r1` CVEs.

## Phase 03–10 — Core Platform, Frontend & Hardening (2026-12-01)
- Built FastAPI control plane, PostgreSQL 24-table schema, Kahn's DAG & cron scheduler, Outbox Dispatcher, RabbitMQ workers with leases/fencing, Redis Pub/Sub + WS replay, React 19 + React Flow UI, Prometheus/Grafana/Loki stack, and automated test/load suites.
