# TaskFlowX API Testing Guide

## 1. Swagger UI
Open [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs), register or log in via `POST /api/v1/auth/login`, copy `access_token`, click **Authorize**, and paste the token.

## 2. Windows PowerShell Examples

```powershell
# Login
$login = Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:8000/api/v1/auth/login" `
  -ContentType "application/json" `
  -Body '{"email":"admin@taskflowx.local","password":"TaskFlowX-Dev-Only-ChangeMe!"}'

$headers = @{ Authorization = "Bearer $($login.access_token)" }

# Current user
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/auth/me" -Headers $headers

# Create workspace
$ws = Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:8000/api/v1/workspaces" `
  -Headers $headers -ContentType "application/json" `
  -Body '{"name":"Analytics","slug":"analytics","description":"Analytics pipelines"}'

# Create and publish workflow
$wf = Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:8000/api/v1/workspaces/$($ws.id)/workflows" `
  -Headers $headers -ContentType "application/json" `
  -Body '{"name":"Daily ETL","publish":true,"dag_definition":{"nodes":[{"node_key":"extract","display_name":"Extract","task_type":"demo.extract"},{"node_key":"load","display_name":"Load","task_type":"demo.load"}],"edges":[{"upstream_node_key":"extract","downstream_node_key":"load"}]}}'

# Trigger idempotent execution request (remains PENDING until Phase 06/07)
Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:8000/api/v1/workflows/$($wf.id)/runs" `
  -Headers ($headers + @{ "Idempotency-Key" = "ps-run-001" }) `
  -ContentType "application/json" -Body '{"trigger_payload":{"source":"powershell"}}'
```

## 3. `curl` Examples

```sh
# Register
curl -s -X POST http://127.0.0.1:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"dev@taskflowx.local","username":"devuser","full_name":"Dev User","password":"StrongPassword123!"}'

# Login & capture access token
TOKEN=$(curl -s -X POST http://127.0.0.1:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"admin@taskflowx.local","password":"TaskFlowX-Dev-Only-ChangeMe!"}' | python -c "import sys,json; print(json.load(sys.stdin)['access_token'])")

# Get current user
curl -s http://127.0.0.1:8000/api/v1/auth/me -H "Authorization: Bearer $TOKEN"
```
