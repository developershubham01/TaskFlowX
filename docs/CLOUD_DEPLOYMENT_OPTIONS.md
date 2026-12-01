# Cloud Deployment Options & Testing Guide

- **Local Dev**: Docker Desktop Kubernetes / `kind` / `minikube` with `values-development.yaml` (`localDependencies.enabled: true`). Not HA.
- **Staging / Production**: EKS / GKE / AKS with managed PostgreSQL (RDS / Cloud SQL), managed RabbitMQ (Amazon MQ / CloudAMQP), managed Redis (ElastiCache / Memorystore), `values-production.yaml`, TLS Ingress, and KEDA.
- **No Paid Cloud Provisioned**: No cloud infrastructure was provisioned in Phase 11.
