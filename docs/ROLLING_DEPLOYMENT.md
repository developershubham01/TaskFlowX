# Rolling Deployment & Rollback

```mermaid
flowchart LR
  Pre["Pre-Upgrade Hook: alembic upgrade head"] -->|"Zero-downtime"| Surge["maxSurge: 1, maxUnavailable: 0"]
  Surge --> Probe["Wait for /health/ready"]
  Probe -->|"Healthy"| Drain["SIGTERM old pods (graceful drain)"]
  Probe -->|"Failed"| Rollback["./scripts/k8s_rollback.ps1 (App only; never auto-downgrade DB)"]
```

- **Database Migrations**: Always write backward-compatible (expand-and-contract) Alembic migrations so old and new API/worker pods can coexist briefly during rolling updates. Never automatically run `alembic downgrade` on rollback.
