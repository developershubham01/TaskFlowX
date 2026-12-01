# Helm Deployment Guide

Chart location: `infrastructure/helm/taskflowx/`

## Helm Lifecycle

```mermaid
flowchart LR
  Lint["helm lint"] --> Hook["Pre-Install/Upgrade Hook: alembic upgrade head"]
  Hook -->|"Success"| Deploy["Deployments Rollout (API, Scheduler, Dispatcher, Workers, Relay, Frontend)"]
  Hook -->|"Failure (backoffLimit: 2)"| Abort["Abort Release"]
  Deploy --> Ready["Readiness Probes (/health/ready, /health)"]
```

## Environments

| Environment | Values File | Dependencies | Autoscaling |
|---|---|---|---|
| Development | `values-development.yaml` | In-cluster StatefulSets (`localDependencies.enabled: true`) | Disabled |
| Staging | `values-staging.yaml` | External / Managed | API HPA + Worker KEDA |
| Production | `values-production.yaml` | External / Managed | API HPA + Worker KEDA + ResourceQuota |

## Commands

```powershell
helm upgrade --install taskflowx infrastructure/helm/taskflowx `
  --namespace taskflowx --create-namespace `
  -f infrastructure/helm/taskflowx/values-development.yaml --wait
```
