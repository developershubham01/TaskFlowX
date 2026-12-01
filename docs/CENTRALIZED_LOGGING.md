# TaskFlowX Centralized Logging

TaskFlowX emits structured JSON logs (`backend/app/core/logging.py`) across `api`, `scheduler`, `dispatcher`, `worker`, and `event-relay`, with secret redaction (`backend/app/core/redaction.py`) and an optional **Loki + Grafana Alloy** profile.

## Application Task Logs vs Infrastructure Logs

- **Task Execution Logs (PostgreSQL + WebSocket)**:
  Workers persist ordered task logs (`task_execution_logs`) and emit `task.log` lifecycle events into `execution_events`. Clients inspect them via `GET /api/v1/runs/{run_id}/logs?level=&search=` or stream them live on `WS /api/v1/ws/runs/{run_id}/logs`.
- **Container / Service Logs (Optional `logging` Profile)**:
  `compose.yaml` defines `loki` (`grafana/loki:3.4.2`) and `alloy` (`grafana/alloy:v1.7.1`) under `profiles: ["logging"]`.
  - Configs live in `infrastructure/loki/loki-config.yml` and `infrastructure/alloy/config.alloy`.
  - **Security Note**: Alloy does **not** mount `/var/run/docker.sock`; it receives/scrapes without privileged Docker socket access.

## PowerShell Commands

```powershell
# Start the core stack plus the optional Loki + Alloy logging profile
docker compose --profile logging up -d --scale worker=3

# Tail structured JSON logs from a specific service
docker compose logs -f --tail 100 event-relay
```
