param([string]$Tag = "0.3.0")
$ErrorActionPreference = "Stop"
$Docker = "$env:LOCALAPPDATA\Programs\DockerDesktop\resources\bin\docker.exe"
& $Docker build -t "taskflowx-api:$Tag" ./backend
& $Docker build -t "taskflowx-frontend:$Tag" ./frontend
Write-Host "Built taskflowx-api:$Tag and taskflowx-frontend:$Tag"
