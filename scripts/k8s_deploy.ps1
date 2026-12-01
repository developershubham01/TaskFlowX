param(
    [string]$Namespace = "taskflowx",
    [ValidateSet("development", "staging", "production")]
    [string]$Environment = "development"
)
$ErrorActionPreference = "Stop"
$Helm = Get-Command helm -ErrorAction SilentlyContinue
if (-not $Helm) {
    throw "Helm CLI is required for cluster deployment. Install via 'winget install Helm.Helm'."
}
helm upgrade --install taskflowx infrastructure/helm/taskflowx `
    --namespace $Namespace --create-namespace `
    -f "infrastructure/helm/taskflowx/values-$Environment.yaml" `
    --wait --timeout 10m
