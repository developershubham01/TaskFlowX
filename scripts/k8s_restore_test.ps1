param([Parameter(Mandatory=$true)][string]$DumpFile, [string]$Namespace = "taskflowx")
$ErrorActionPreference = "Stop"
if (-not (Test-Path $DumpFile)) { throw "Dump file not found: $DumpFile" }
$Kubectl = "$env:LOCALAPPDATA\Programs\DockerDesktop\resources\bin\kubectl.exe"
& $Kubectl exec -n $Namespace statefulset/taskflowx-postgres -- psql -U taskflowx -d postgres -c "DROP DATABASE IF EXISTS taskflowx_k8s_restore_test;" -c "CREATE DATABASE taskflowx_k8s_restore_test;"
Get-Content $DumpFile -Raw | & $Kubectl exec -i -n $Namespace statefulset/taskflowx-postgres -- psql -U taskflowx -d taskflowx_k8s_restore_test -v ON_ERROR_STOP=1
& $Kubectl exec -n $Namespace statefulset/taskflowx-postgres -- psql -U taskflowx -d postgres -c "DROP DATABASE IF EXISTS taskflowx_k8s_restore_test;"
Write-Host "Kubernetes disposable restore verification PASSED."
