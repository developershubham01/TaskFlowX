param(
    [Parameter(Mandatory=$true)][ValidateRange(1, 20)][int]$Replicas,
    [string]$Namespace = "taskflowx"
)
$ErrorActionPreference = "Stop"
$Kubectl = "$env:LOCALAPPDATA\Programs\DockerDesktop\resources\bin\kubectl.exe"
& $Kubectl scale deployment/taskflowx-worker --replicas=$Replicas -n $Namespace
& $Kubectl rollout status deployment/taskflowx-worker -n $Namespace --timeout=120s
