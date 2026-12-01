# Kubernetes Testing Guide

- **Helm Lint & Render**:
  ```powershell
  docker run --rm -v "${PWD}/infrastructure/helm/taskflowx:/chart:ro" alpine/helm:3.17.3 lint /chart -f /chart/values-development.yaml
  ```
- **Live Cluster Verification** (once Docker Desktop Kubernetes is enabled):
  1. `.\scripts\k8s_setup.ps1`
  2. `.\scripts\k8s_deploy.ps1 -Environment development`
  3. `.\scripts\k8s_verify.ps1`
  4. `.\scripts\k8s_scale_workers.ps1 -Replicas 3`
  5. `.\scripts\k8s_backup.ps1` & `.\scripts\k8s_restore_test.ps1 -DumpFile <file>`
