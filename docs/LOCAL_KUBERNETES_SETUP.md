# Local Kubernetes Setup (Windows)

## Prerequisites Check

- **Docker Desktop**: Installed (`4.100.1`, Engine `29.9.3`).
- **`kubectl`**: Installed at `%LOCALAPPDATA%\Programs\DockerDesktop\resources\bin\kubectl.exe`.
- **Helm**: Not installed on host (install via `winget install Helm.Helm` or use containerized `alpine/helm:3.17.3`).
- **Docker Desktop Kubernetes**: Currently disabled (`kubectl config get-contexts` is empty).

## Enabling Local Kubernetes

1. Open **Docker Desktop → Settings → Kubernetes → Enable Kubernetes → Apply & Restart**.
2. Verify connectivity in PowerShell:

```powershell
$Kubectl = "$env:LOCALAPPDATA\Programs\DockerDesktop\resources\bin\kubectl.exe"
& $Kubectl config use-context docker-desktop
& $Kubectl get nodes
& $Kubectl get storageclass
```

3. Run setup and deploy:

```powershell
.\scripts\k8s_setup.ps1
# Create taskflowx-secrets in namespace taskflowx (see docs/SECRETS_MANAGEMENT.md)
.\scripts\k8s_deploy.ps1 -Environment development
.\scripts\k8s_verify.ps1
```

> [!NOTE]
> Single-node local Kubernetes (`docker-desktop`, `kind`, or `minikube`) does **not** provide high availability. Do not delete existing Docker Compose volumes (`postgres-data`, `rabbitmq-data`, `redis-data`).
