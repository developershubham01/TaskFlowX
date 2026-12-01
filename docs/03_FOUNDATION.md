# 03 — Foundation and local development

## Implement
- Scaffold Python and React/TypeScript projects with locked dependencies, linting, formatting and test runners. Add config via environment variables (Pydantic settings), local structured logging, `GET /health/live` and `/health/ready` with bounded dependency checks.
- Compose PostgreSQL, RabbitMQ (management UI for local use), Redis, API and frontend. Add health checks, named volumes and a dedicated migration command/job. Bind management interfaces to localhost; use local-only credentials and `.env.example` without secrets. Add service entrypoints for later phases without claiming functionality yet.
- Makefile targets: `up`, `down`, `migrate`, `test`, `lint`, `logs`, `demo` (add as each becomes functional). Document OS prerequisites and explicit Docker Compose command alternatives.

## Acceptance
`docker compose config` succeeds; services start and health endpoints respond; basic backend and frontend tests pass; no secret is tracked. If Docker is unavailable report this accurately and still run feasible static/unit checks.

## Prompt
Read the master prompt and docs 00–03. Implement phase 03 only. Create real files, run available checks, update the implementation status and README, then report checkpoint results.
