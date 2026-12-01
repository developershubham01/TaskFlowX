# Autoscaling Guide (HPA & KEDA)

```mermaid
flowchart LR
  RMQ["RabbitMQ Priority Queues (critical, high, normal, low)"] -->|"QueueLength >= 10"| KEDA["KEDA ScaledObject"]
  KEDA -->|"Scale 2..20 replicas"| Worker["taskflowx-worker Deployment"]
  CPU["API CPU Utilization >= 70%"] --> HPA["API HorizontalPodAutoscaler (2..10 replicas)"]
  HPA --> API["taskflowx-api Deployment"]
```

- **Mutually Exclusive Worker Scaling**: `templates/autoscaling.yaml` enforces `and .Values.worker.hpa.enabled (not .Values.worker.keda.enabled)` so HPA and KEDA never fight over `taskflowx-worker`.
- **Graceful Worker Draining**: `terminationGracePeriodSeconds: 60` + `STOPSIGNAL SIGTERM` allows active tasks to finish or cleanly release leases before pod termination.
- **Verification Status**: Manifests are Helm-validated; runtime HPA/KEDA scaling requires an active cluster with `metrics-server` / KEDA installed (`NOT RUN` locally).
