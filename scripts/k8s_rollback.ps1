param([string]$Namespace = "taskflowx", [int]$Revision = 0)
$ErrorActionPreference = "Stop"
if ($Revision -gt 0) {
    helm rollback taskflowx $Revision -n $Namespace --wait
} else {
    helm rollback taskflowx -n $Namespace --wait
}
Write-Host "Rolled back Helm release taskflowx in namespace $Namespace. (Note: DB migrations are never auto-downgraded.)"
