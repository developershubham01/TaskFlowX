# Worker Scaling Guide

## Horizontal Scaling with Docker Compose
`dispatcher` and `worker` services have no fixed `container_name` or host port bindings, allowing seamless replica scaling:

```powershell
docker compose up -d --build --scale worker=3
```

- **Competing Consumers**: All worker replicas consume from shared `taskflowx.tasks.*` queues with bounded `prefetch_count` (`8`) and per-worker `worker_concurrency` (`4`).
- **Graceful Draining**: On `SIGTERM`/`SIGINT`, workers set `status = DRAINING`, stop polling new messages, finish in-flight tasks up to `stop_grace_period: 30s`, and mark `OFFLINE`.
- **Future Kubernetes Autoscaling (Phase 11)**: Kubernetes HPA / KEDA scaling based on RabbitMQ queue depth and Prometheus metrics will be added in Phase 11 (not implemented yet).
