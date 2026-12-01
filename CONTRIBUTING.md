# Contributing to TaskFlowX

Thank you for your interest in **TaskFlowX**!

## Development Workflow
1. Fork and clone the repository.
2. Copy `.env.example` to `.env` or run `python scripts/init_env.py`.
3. Start dependencies: `docker compose up -d --wait postgres rabbitmq redis`.
4. Run quality gates before opening a PR:
   - **Backend**: `ruff format --check . ../scripts`, `ruff check . ../scripts`, `mypy app`, `pytest -q`
   - **Frontend**: `npm run format:check`, `npm run lint`, `npm test`, `npm run build`
   - **Helm**: `helm lint infrastructure/helm/taskflowx`

## Pull Request Guidelines
- Keep changes scoped and preserve existing tests and documentation accuracy.
- Never commit `.env` files, database dumps (`*.sql`), access tokens, or Kubernetes secrets.
- Run `gitleaks` before pushing changes.

## Licensing Notice
No open-source license has been formally assigned yet; a license selection is required before third-party redistribution.
