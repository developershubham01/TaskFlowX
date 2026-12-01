# 02 — Target repository tree

This is a proposed end-state structure. The AI agent creates files phase by phase; adjust minor names if necessary and document differences.

```text
taskflowx/
├── README.md
├── MASTER_PROMPT.md
├── .env.example
├── .gitignore
├── Makefile
├── compose.yaml
├── docs/
│   ├── 00_PROJECT_REQUIREMENTS.md
│   ├── 01_SYSTEM_ARCHITECTURE.md
│   ├── 02_PROJECT_TREE.md
│   ├── 03_FOUNDATION.md
│   ├── 04_DATABASE.md
│   ├── 05_AUTH_AND_API.md
│   ├── 06_DAG_SCHEDULER.md
│   ├── 07_QUEUE_AND_WORKERS.md
│   ├── 08_REALTIME_MONITORING.md
│   ├── 09_REACT_FRONTEND.md
│   ├── 10_TESTING_AND_SECURITY.md
│   ├── 11_DEVOPS_AND_DEPLOYMENT.md
│   ├── 12_FINAL_DEMO_AND_RESUME.md
│   └── IMPLEMENTATION_STATUS.md
├── backend/
│   ├── pyproject.toml
│   ├── Dockerfile
│   ├── alembic.ini
│   ├── migrations/
│   │   ├── env.py
│   │   └── versions/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py
│   │   ├── core/
│   │   │   ├── config.py
│   │   │   ├── security.py
│   │   │   ├── logging.py
│   │   │   └── metrics.py
│   │   ├── db/
│   │   │   ├── session.py
│   │   │   └── models.py
│   │   ├── schemas/
│   │   │   ├── auth.py
│   │   │   ├── workflow.py
│   │   │   └── run.py
│   │   ├── api/
│   │   │   ├── dependencies.py
│   │   │   ├── auth.py
│   │   │   ├── workspaces.py
│   │   │   ├── workflows.py
│   │   │   ├── runs.py
│   │   │   ├── schedules.py
│   │   │   └── websocket.py
│   │   ├── services/
│   │   │   ├── workflow_service.py
│   │   │   ├── run_service.py
│   │   │   └── event_service.py
│   │   ├── scheduler/
│   │   │   ├── main.py
│   │   │   ├── dag.py
│   │   │   ├── cron.py
│   │   │   ├── state_machine.py
│   │   │   └── recovery.py
│   │   ├── messaging/
│   │   │   ├── broker.py
│   │   │   ├── dispatcher.py
│   │   │   └── topology.py
│   │   ├── worker/
│   │   │   ├── main.py
│   │   │   ├── executor.py
│   │   │   ├── registry.py
│   │   │   ├── heartbeat.py
│   │   │   └── tasks/
│   │   │       ├── demo.py
│   │   │       └── analytics.py
│   │   └── events/
│   │       └── relay.py
│   └── tests/
│       ├── unit/
│       ├── integration/
│       └── resilience/
├── frontend/
│   ├── package.json
│   ├── Dockerfile
│   ├── vite.config.ts
│   └── src/
│       ├── main.tsx
│       ├── App.tsx
│       ├── api/
│       ├── components/
│       ├── pages/
│       ├── hooks/
│       ├── types/
│       └── tests/
├── infrastructure/
│   ├── kubernetes/
│   │   ├── base/
│   │   └── overlays/dev/
│   ├── prometheus/prometheus.yml
│   └── grafana/provisioning/
├── examples/
│   └── demo_workflow.json
├── scripts/
│   ├── seed_demo.py
│   └── smoke_test.py
├── load_tests/
│   └── locustfile.py
└── .github/workflows/
    └── ci.yml
```

Add package `__init__.py` files, frontend TypeScript/HTML configuration, dependency lockfiles and generated migrations as appropriate. Keep credentials, virtual environments, node_modules and local runtime data out of Git.
