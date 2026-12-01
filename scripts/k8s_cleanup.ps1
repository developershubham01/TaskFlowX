param([string]$Namespace = "taskflowx", [switch]$ConfirmCleanup)
$ErrorActionPreference = "Stop"
if (-not $ConfirmCleanup) {
    throw "Destructive operation: pass -ConfirmCleanup to uninstall Helm release '$Namespace'. Docker Compose volumes are never touched."
}
helm uninstall taskflowx -n $Namespace
$Kubectl = "$env:LOCALAPPDATA\Programs\DockerDesktop\resources\bin\kubectl.exe"
& $Kubectl delete namespace $Namespace --ignore-not-found
