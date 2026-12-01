# Scheduler Testing & Demonstration Guide

## Running Automated Tests (PowerShell)

```powershell
cd backend
uv run --locked python -m ruff check . ../scripts
uv run --locked python -m ruff format --check . ../scripts
uv run --locked python -m mypy app

$env:TASKFLOWX_INTEGRATION = "1"
$env:TASKFLOWX_DATABASE_URL = ((Get-Content ../.env | Where-Object { $_ -match "^TASKFLOWX_DATABASE_URL=" }) -replace "^TASKFLOWX_DATABASE_URL=", "")
$env:TASKFLOWX_RABBITMQ_URL = ((Get-Content ../.env | Where-Object { $_ -match "^TASKFLOWX_RABBITMQ_URL=" }) -replace "^TASKFLOWX_RABBITMQ_URL=", "")
$env:TASKFLOWX_REDIS_URL = ((Get-Content ../.env | Where-Object { $_ -match "^TASKFLOWX_REDIS_URL=" }) -replace "^TASKFLOWX_REDIS_URL=", "")
uv run --locked python -m pytest -v
```

## Running the Live Scheduler Demo

```powershell
# Ensure Docker Compose stack is running
docker compose up -d --build

# Run demo against live API + live Docker scheduler
& 'C:\Users\shubh\AppData\Local\Python\bin\python.exe' scripts/demo_scheduler.py

# Inspect generated outbox events & scheduler heartbeat
docker compose exec -T postgres psql -U taskflowx -d taskflowx -c "SELECT id, topic, status, idempotency_key FROM outbox_events ORDER BY created_at DESC LIMIT 5;"
docker compose exec -T postgres psql -U taskflowx -d taskflowx -c "SELECT instance_id, status, last_heartbeat_at FROM scheduler_instances;"
```
