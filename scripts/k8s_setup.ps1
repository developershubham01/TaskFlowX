param([string]$Namespace = "taskflowx")
$ErrorActionPreference = "Stop"
$Kubectl = "$env:LOCALAPPDATA\Programs\DockerDesktop\resources\bin\kubectl.exe"
& $Kubectl cluster-info
& $Kubectl get nodes
& $Kubectl create namespace $Namespace --dry-run=client -o yaml | & $Kubectl apply -f -
Write-Host "Namespace '$Namespace' is ready. Create secret 'taskflowx-secrets' before deploying."
