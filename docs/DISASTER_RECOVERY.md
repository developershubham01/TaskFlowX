# Disaster Recovery — Kubernetes

```mermaid
flowchart LR
  Backup["scripts/k8s_backup.ps1 (pg_dump)"] --> Store["Encrypted Off-Cluster Storage"]
  Store --> Restore["scripts/k8s_restore_test.ps1 (Disposable DB)"]
  Restore --> Reconcile["Scheduler & Dispatcher Reconcile Pending/Outbox State"]
```

- **Authoritative State**: PostgreSQL (`taskflowx`).
- **Reconstructable / Transient**: RabbitMQ queues (re-published from PostgreSQL `outbox_events`), Redis cache/PubSub, Prometheus TSDB, Grafana dashboards (provisioned from Git).
- **Compose Verified**: `scripts/backup_restore_verify.ps1` restored 24 tables (`5edb2c852910`). Kubernetes `k8s_backup.ps1` / `k8s_restore_test.ps1` are ready for live cluster execution.
