param([string]$Namespace = "taskflowx", [string]$OutDir = "reports\backup")
$ErrorActionPreference = "Stop"
$Kubectl = "$env:LOCALAPPDATA\Programs\DockerDesktop\resources\bin\kubectl.exe"
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$File = Join-Path $OutDir ("k8s_taskflowx_" + (Get-Date -Format "yyyyMMdd_HHmmss") + ".sql")
& $Kubectl exec -n $Namespace statefulset/taskflowx-postgres -- pg_dump -U taskflowx -d taskflowx --no-owner --no-privileges > $File
Write-Host "Kubernetes PostgreSQL backup saved to $File"
