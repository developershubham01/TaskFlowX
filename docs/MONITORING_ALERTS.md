# TaskFlowX Monitoring Alerts

Prometheus evaluates 14 alert rules defined in `infrastructure/prometheus/alerts.yml` and routes firing alerts to Alertmanager (`prom/alertmanager:v0.28.1`, `infrastructure/alertmanager/alertmanager.yml`).

## Alert Rules Summary

| Alert | Severity | Condition |
|---|---|---|
| `TaskFlowXServiceDown` | `critical` | `up == 0` for `1m` |
| `TaskFlowXApiHigh5xxRate` | `critical` | 5xx HTTP ratio > 5% for `2m` |
| `TaskFlowXApiHighLatencyP95` | `warning` | p95 HTTP latency > 1s for `3m` |
| `TaskFlowXNoActiveWorkers` | `critical` | `count(up{job="taskflowx-worker"} == 1) == 0` for `1m` |
| `TaskFlowXDispatcherBacklogHigh` | `warning` | `taskflowx_dispatcher_backlog > 100` for `2m` |
| `TaskFlowXDispatcherDeadEvents` | `critical` | `increase(taskflowx_dispatcher_dead_total[5m]) > 0` |
| `TaskFlowXEventRelayBacklogHigh` | `warning` | `taskflowx_relay_backlog > 200` for `2m` |
| `TaskFlowXEventRelayFailures` | `warning` | `increase(taskflowx_relay_events_failed_total[5m]) > 0` |
| `TaskFlowXSchedulerTickSlow` | `warning` | p95 scheduler tick > 2s for `3m` |
| `TaskFlowXLeaseRecoveriesSpiking` | `warning` | `increase(taskflowx_scheduler_recovered_leases_total[5m]) > 3` |
| `TaskFlowXWsSlowClientDrops` | `warning` | `increase(taskflowx_ws_dropped_clients_total[5m]) > 5` |
| `TaskFlowXPostgresDown` | `critical` | `pg_up == 0` for `1m` |
| `TaskFlowXRedisDown` | `critical` | `redis_up == 0` for `1m` |
| `TaskFlowXRabbitMQQueueBacklog` | `warning` | RabbitMQ ready messages > 500 for `3m` |

## PowerShell Verification

```powershell
# Inspect loaded alert rules in Prometheus
(Invoke-RestMethod -Uri "http://127.0.0.1:9090/api/v1/rules").data.groups.rules | Select-Object name, state
```
