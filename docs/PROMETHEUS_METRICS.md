# TaskFlowX Prometheus Metrics

Prometheus (`prom/prometheus:v3.2.1`, `http://127.0.0.1:9090`) scrapes all 5 Python services plus PostgreSQL, Redis, and RabbitMQ exporters every `10s`.

## Scrape Targets (`infrastructure/prometheus/prometheus.yml`)

| Job Name | Target / Discovery | Port | Path |
|---|---|---|---|
| `taskflowx-api` | `api:8000` | `8000` | `/metrics` |
| `taskflowx-scheduler` | `scheduler:8001` | `8001` | `/metrics` |
| `taskflowx-dispatcher` | `dispatcher:8002` | `8002` | `/metrics` |
| `taskflowx-worker` | `dns_sd_configs` (`worker`, A record, port `8003`) | `8003` | `/metrics` |
| `taskflowx-event-relay` | `event-relay:8004` | `8004` | `/metrics` |
| `rabbitmq` | `rabbitmq:15692` | `15692` | `/metrics` |
| `postgres-exporter` | `postgres-exporter:9187` | `9187` | `/metrics` |
| `redis-exporter` | `redis-exporter:9121` | `9121` | `/metrics` |
| `prometheus` | `localhost:9090` | `9090` | `/metrics` |

## Key Application Metrics

- **API (`backend/app/core/metrics.py`)**:
  - `taskflowx_http_requests_total` (`method`, `route`, `status_code`)
  - `taskflowx_http_request_duration_seconds` (`method`, `route`)
  - `taskflowx_ws_active_connections` (`channel_type`)
  - `taskflowx_ws_messages_sent_total` (`channel_type`)
  - `taskflowx_ws_dropped_clients_total` (`reason`)
  - `taskflowx_ws_tickets_issued_total` (`scope`)
- **Scheduler (`backend/app/scheduler/service.py`)**:
  - `taskflowx_scheduler_ticks_total`, `taskflowx_scheduler_tick_duration_seconds`, `taskflowx_scheduler_queued_tasks_total`, `taskflowx_scheduler_recovered_leases_total`, `taskflowx_scheduler_cron_triggers_total`
- **Dispatcher (`backend/app/messaging/dispatcher.py`)**:
  - `taskflowx_dispatcher_published_total`, `taskflowx_dispatcher_retries_total`, `taskflowx_dispatcher_dead_total`, `taskflowx_dispatcher_backlog`
- **Worker (`backend/app/worker/service.py`)**:
  - `taskflowx_worker_tasks_started_total`, `taskflowx_worker_tasks_completed_total`, `taskflowx_worker_task_duration_seconds`, `taskflowx_worker_active_tasks`, `taskflowx_worker_heartbeats_total`
- **Event Relay (`backend/app/events/relay.py`)**:
  - `taskflowx_relay_events_published_total`, `taskflowx_relay_events_failed_total`, `taskflowx_relay_backlog`, `taskflowx_relay_publish_latency_seconds`

## PowerShell Verification

```powershell
cd backend
uv run --locked python ..\scripts\demo_metrics.py
```
