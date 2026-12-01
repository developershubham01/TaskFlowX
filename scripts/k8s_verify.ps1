param([string]$Namespace = "taskflowx")
$ErrorActionPreference = "Stop"
$Kubectl = "$env:LOCALAPPDATA\Programs\DockerDesktop\resources\bin\kubectl.exe"
& $Kubectl get pods -n $Namespace
& $Kubectl get svc,ingress -n $Namespace
& $Kubectl rollout status deployment/taskflowx-api -n $Namespace --timeout=120s
& $Kubectl rollout status deployment/taskflowx-frontend -n $Namespace --timeout=120s
