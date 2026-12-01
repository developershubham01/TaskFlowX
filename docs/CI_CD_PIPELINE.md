# CI/CD Pipeline

Workflows in `.github/workflows/`:
- [ci.yml](file:///C:/Users/shubh/Documents/Codex/2026-12-01/taskflowx-readme-md-master-prompt-md/outputs/TaskFlowX/.github/workflows/ci.yml)
- [docker-build.yml](file:///C:/Users/shubh/Documents/Codex/2026-12-01/taskflowx-readme-md-master-prompt-md/outputs/TaskFlowX/.github/workflows/docker-build.yml)
- [deploy.yml](file:///C:/Users/shubh/Documents/Codex/2026-12-01\taskflowx-readme-md-master-prompt-md\outputs\TaskFlowX\.github\workflows\deploy.yml)

```mermaid
flowchart LR
  PR["Push / Pull Request"] --> BE["Backend (Ruff, Mypy, Pytest + Postgres/RabbitMQ/Redis)"]
  PR --> FE["Frontend (Prettier, ESLint, Vitest, Build)"]
  PR --> SEC["Security (Bandit, pip-audit, npm audit, Gitleaks)"]
  PR --> K8S["Kubernetes (Helm lint/template, Trivy config)"]
  BE & FE & SEC & K8S -->|"main / tag"| IMG["Docker Build & Push GHCR + Trivy Image Scan"]
  IMG -->|"workflow_dispatch + approval"| DEP["Helm Deploy & Rollout Verification"]
```

*(Note: No remote GitHub Actions run has been executed from this local workspace.)*
