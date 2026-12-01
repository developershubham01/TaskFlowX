# 11 — Docker, CI/CD and Kubernetes

## Implement
- Multi-stage or slim Docker images, non-root runtime, pinned dependencies, `.dockerignore`, graceful shutdown, resource budgets and health probes. Compose includes API, scheduler, dispatcher, workers, event relay, frontend, PostgreSQL, RabbitMQ, Redis, Prometheus/Grafana; optional monitoring profile. Migration one-shot service; ensure DB migrations before app readiness. Document `docker compose up -d --build --scale worker=3` and commands that match actual service names.
- GitHub Actions: backend lint/types/tests, frontend lint/build/tests, integration services, image builds, optional security scans. Do not push images or deploy without credentials/explicit setup. No secrets in logs or repo.
- Kubernetes dev manifests: Namespace, ConfigMap, Secret example (no real secret), Deployment for API/scheduler/dispatcher/worker/relay/frontend, Services, migration Job, probes, resource requests/limits, optional Ingress with TLS instructions, NetworkPolicy if supported. Use local dev stateful dependencies or documented externally managed PostgreSQL/RabbitMQ/Redis; do not claim production HA. Avoid running migrations in every replica. Provide worker scaling via `kubectl scale`; optional KEDA RabbitMQ queue-length autoscaling if KEDA is installed and verified. Use one scheduler initially, test multiple replicas separately. Document backup/restore and rollback constraints.

## Acceptance
Fresh Compose setup works and three workers execute sample DAG. CI workflow locally linted and actual remote run status if available. Kubernetes manifests render/validate; if a cluster is available deploy to local kind/minikube and smoke test; otherwise mark deployment NOT RUN. No unapproved public deployment.

## Prompt
Implement phase 11 after core tests pass. Verify Compose and available Kubernetes checks. Update README with exact commands and limitations.
