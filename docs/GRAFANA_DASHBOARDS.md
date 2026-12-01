# TaskFlowX Grafana Dashboards

Grafana (`grafana/grafana:11.5.2`, `http://127.0.0.1:3000`, default dev credentials `admin` / `taskflowx-dev-grafana`) is auto-provisioned via `infrastructure/grafana/provisioning/`.

## Provisioning Layout

- Datasource: `infrastructure/grafana/provisioning/datasources/datasource.yml` (`Prometheus`, `http://prometheus:9090`).
- Dashboard Provider: `infrastructure/grafana/provisioning/dashboards/dashboard.yml`.
- Dashboard JSONs (`infrastructure/grafana/provisioning/dashboards/json/`):

| File | UID | Title | Focus |
|---|---|---|---|
| `01_system_overview.json` | `tfx-overview` | TaskFlowX — 1. System Overview | Up targets, API RPS, latency, active tasks, relay/dispatcher backlogs |
| `02_workers.json` | `tfx-workers` | TaskFlowX — 2. Distributed Worker Monitoring | Per-worker active tasks, task completions, execution duration, heartbeats |
| `03_rabbitmq_dispatcher.json` | `tfx-rabbitmq` | TaskFlowX — 3. RabbitMQ and Dispatcher Monitoring | Outbox backlog, publish/retry/dead rates, RabbitMQ queues & channels |
| `04_workflow_scheduler.json` | `tfx-perf` | TaskFlowX — 4. Workflow & Scheduler Performance | Scheduler tick rate & duration, queued tasks, recovered leases, cron triggers |
| `05_api_websocket.json` | `tfx-api-ws` | TaskFlowX — 5. API and WebSocket Monitoring | HTTP status rates, p95 latency, active WS connections, WS messages & drops |
| `06_database_redis.json` | `tfx-db-redis` | TaskFlowX — 6. Database, Redis and Event Relay | PostgreSQL connections/transactions, Redis memory/ops, Event Relay latency |

## PowerShell Check

```powershell
# List provisioned dashboards via Grafana HTTP API
$pair = "admin:taskflowx-dev-grafana"
$b64 = [Convert]::ToBase64String([Text.Encoding]::ASCII.GetBytes($pair))
Invoke-RestMethod -Uri "http://127.0.0.1:3000/api/search?type=dash-db" -Headers @{ Authorization = "Basic $b64" }
```
