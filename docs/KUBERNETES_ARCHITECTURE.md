# Kubernetes Architecture — TaskFlowX

## Cluster Topology

```mermaid
flowchart TB
  Client["Browser / API Client"] --> Ingress["NGINX Ingress Controller (TLS, WS Upgrades)"]
  Ingress -->|"/, /assets"| FE["Frontend Deployment (nginx-unprivileged)"]
  Ingress -->|"/api, /health, /api/v1/ws/*"| API["API Deployment (FastAPI + Uvicorn)"]

  API --> PG[("PostgreSQL (StatefulSet / Managed)")]
  API --> Redis[("Redis (StatefulSet / Managed)")]

  Sched["Scheduler Deployment (1 replica)"] --> PG
  Disp["Dispatcher Deployment"] --> PG
  Disp --> RMQ[("RabbitMQ (StatefulSet / Managed)")]
  Workers["Worker Deployment (HPA / KEDA)"] --> RMQ
  Workers --> PG
  Relay["Event Relay Deployment"] --> PG
  Relay --> Redis
  Redis -.->|Pub/Sub| API
```

## Networking & Isolation

- **Public Entrypoint**: Only the Ingress (`/` -> `frontend`, `/api` & `/health` -> `api`) is exposed externally.
- **Internal-Only Services**: PostgreSQL (`5432`), RabbitMQ (`5672`), and Redis (`6379`) use `ClusterIP` Services and are never exposed via Ingress.
- **NetworkPolicy**: `taskflowx-default-deny-ingress` restricts pod ingress to pods in the same release and `ingress-nginx`.
