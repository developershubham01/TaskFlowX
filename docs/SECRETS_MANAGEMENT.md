# Secrets Management

No real Kubernetes `Secret` manifests are committed to Git. Create `taskflowx-secrets` in namespace `taskflowx` before deploying:

```powershell
$Kubectl = "$env:LOCALAPPDATA\Programs\DockerDesktop\resources\bin\kubectl.exe"
& $Kubectl create secret generic taskflowx-secrets -n taskflowx `
  --from-literal=POSTGRES_USER=taskflowx `
  --from-literal=POSTGRES_PASSWORD='<strong-password>' `
  --from-literal=RABBITMQ_DEFAULT_USER=taskflowx `
  --from-literal=RABBITMQ_DEFAULT_PASS='<strong-password>' `
  --from-literal=TASKFLOWX_DATABASE_URL='postgresql+psycopg://taskflowx:<strong-password>@postgres:5432/taskflowx' `
  --from-literal=TASKFLOWX_RABBITMQ_URL='amqp://taskflowx:<strong-password>@rabbitmq:5672/' `
  --from-literal=TASKFLOWX_REDIS_URL='redis://redis:6379/0' `
  --from-literal=TASKFLOWX_JWT_SECRET_KEY='<32+-byte-random-secret>'
```

- **Production**: Use External Secrets Operator or cloud secret managers (AWS Secrets Manager / GCP Secret Manager / Azure Key Vault). Rotate `TASKFLOWX_JWT_SECRET_KEY` and DB/broker credentials periodically and restart deployments (`kubectl rollout restart`).
