# Execution Testing & Demonstration Guide

## Automated Test Suite (PowerShell)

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

## Live Docker Demonstration Scripts

```powershell
# 1. End-to-end Diamond ETL execution
& 'C:\Users\shubh\AppData\Local\Python\bin\python.exe' scripts/demo_execution.py

# 2. Parallel execution across 3 scaled workers
& 'C:\Users\shubh\AppData\Local\Python\bin\python.exe' scripts/demo_parallel_workers.py

# 3. Automatic retry on transient failure
& 'C:\Users\shubh\AppData\Local\Python\bin\python.exe' scripts/demo_retry.py

# 4. Expired worker lease recovery
cd backend
$env:TASKFLOWX_DATABASE_URL = ((Get-Content ../.env | Where-Object { $_ -match "^TASKFLOWX_DATABASE_URL=" }) -replace "^TASKFLOWX_DATABASE_URL=", "")
uv run --locked python ../scripts/demo_worker_recovery.py
```
