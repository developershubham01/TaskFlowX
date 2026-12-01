# TaskFlowX

Distributed task scheduling and workflow automation, implemented in verified phases.
**Current checkpoint: Phase 03 — Foundation.** The execution engine, authentication,
DAG editor, and production deployment are future work, not implemented features.

This checkpoint provides a FastAPI application, a React/TypeScript/Tailwind service-health
screen, environment validation, structured JSON logging, bounded dependency probes,
dependency locks, tests, and a local Compose configuration. PostgreSQL owns durable state
in the planned architecture; RabbitMQ delivers work; Redis supports transient functions.
See [the architecture](docs/01_SYSTEM_ARCHITECTURE.md) and
[implementation status](docs/IMPLEMENTATION_STATUS.md).

## Prerequisites

- Docker Engine/Desktop with Linux containers and Docker Compose v2 for the full local stack.
  On Windows use Docker Desktop with WSL2. Docker is **not available on the validation host**.
- For host development: Python 3.12–3.14, `uv` 0.13.10, Node.js 24 LTS and npm.
  Python 3.14.5 and Node.js 24.17.0 were used for the checks reported here.
- GNU Make is optional. Every target has a direct command below; PowerShell does not need Make.
- Ports 5173, 8000, 5432, 5672, 15672, and 6379 must be free.

Use a working Python interpreter. The validation host's bare `python` command points to a
missing installation; its working command is
`& 'C:\Users\shubh\AppData\Local\Python\bin\python.exe'` in PowerShell.
Substitute that command for `python` where necessary. Do not change global PATH just to run this project.

## Start with Docker Compose

Run from the `TaskFlowX` directory:

```sh
python scripts/init_env.py
docker compose config --quiet
docker compose up -d --build
docker compose ps
python scripts/smoke_test.py
```

The setup script generates unique local passwords in `.env` and refuses to overwrite an
existing file. `.env.example` contains no passwords. Do not use `cp .env.example .env`:
the template intentionally has blank required credentials. Generated credentials use
URL-safe hexadecimal characters. If you supply your own credentials, percent-encode them
in URLs; Compose interpolates its user/password variables directly into internal URLs.

Open the frontend at [localhost:5173](http://localhost:5173), the API docs at
[localhost:8000/docs](http://localhost:8000/docs), and RabbitMQ management at
[localhost:15672](http://localhost:15672). RabbitMQ credentials are in your local `.env`.
All published ports bind to loopback. The frontend proxies `/health/` to the API.

Compose starts PostgreSQL, runs the one-shot `migrate` service, and waits for RabbitMQ
health before creating the API. Redis readiness does not gate durable dependencies.
The Alembic runner is real, but **there are no domain schema revisions in Phase 03**;
`upgrade head` only establishes the migration baseline. Phase 04 adds tables and revisions.
The health endpoint currently checks connectivity, not schema version compatibility.

```sh
docker compose logs -f --tail=100
docker compose run --rm migrate
docker compose down
```

`down` preserves named database/broker/cache volumes. Existing volumes retain their initial
credentials: regenerating `.env` does not rotate existing PostgreSQL/RabbitMQ accounts.
Do not use `down --volumes` unless you intend to destroy local data.

## Develop on the host

Initialize `.env` once as above, then start only dependencies:

```sh
docker compose up -d postgres rabbitmq redis
python -m pip install uv==0.13.10
cd backend
uv sync --locked --python 3.12
uv run --locked --env-file ../.env python -m alembic upgrade head
uv run --locked --env-file ../.env python -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --reload --no-access-log --no-proxy-headers
```

Use `--python 3.14` instead if that is your installed supported interpreter. Run in another terminal:

```sh
cd frontend
npm ci
npm run dev
```

Vite proxies `/health/` to `127.0.0.1:8000`; credentials never enter frontend environment
variables or the JavaScript bundle. The UI fetches once on mount and on explicit refresh,
aborts on unmount, and times out after five seconds. It shows actual API results, not sample metrics.

Without PostgreSQL/RabbitMQ/Redis, the API can still start: liveness returns 200 and
readiness returns 503. Unit tests and frontend tests do not require those services.

## Checks

From `backend`:

```sh
uv sync --locked
uv run --locked python -m ruff check . ../scripts
uv run --locked python -m ruff format --check . ../scripts
uv run --locked python -m mypy app
uv run --locked python -m pytest -q
uv run --locked python -m alembic upgrade head --sql
```

From `frontend`:

```sh
npm ci
npm run lint
npm run format:check
npm test
npm run build
```

Opt into the real-service integration test after starting all dependencies. In PowerShell,
from `backend`:

```powershell
$env:TASKFLOWX_INTEGRATION = '1'
uv run --locked --env-file ../.env python -m pytest -q -m integration
Remove-Item Env:TASKFLOWX_INTEGRATION
```

In POSIX shells:

```sh
TASKFLOWX_INTEGRATION=1 uv run --locked --env-file ../.env python -m pytest -q -m integration
```

The default suite explicitly skips this integration test. A passing unit test with injected
probes is not proof that PostgreSQL, RabbitMQ, Redis, Docker images, or Compose work together.

| Make target | Direct command(s) |
|---|---|
| `up` | `docker compose up -d --build` |
| `down` | `docker compose down` |
| `migrate` | `docker compose run --rm migrate` |
| `logs` | `docker compose logs -f --tail=100` |
| `test` | Backend `uv run --locked python -m pytest`; frontend `npm test` |
| `lint` | Backend Ruff check/format-check and mypy; frontend lint/format-check/build above |
| `format` | Backend `uv run --locked python -m ruff check --fix . ../scripts`, then `uv run --locked python -m ruff format . ../scripts`; frontend `npm run format` |

`demo` is deliberately absent until a workflow can actually execute. The current
`scripts/smoke_test.py` checks only health endpoints and requires all three dependencies healthy.

## Health and logging contract

| Endpoint | Behavior |
|---|---|
| `GET /health/live` | 200 with `{"status":"alive"}` regardless of dependency availability |
| `GET /health/ready` | Concurrent PostgreSQL `SELECT 1`, RabbitMQ connect/channel, Redis PING |
| All required dependencies healthy | 200, `status: ready` |
| Redis down only | 200, `status: degraded`, Redis marked `down` |
| PostgreSQL or RabbitMQ down | 503, `status: not_ready` |

Each check has a two-second default deadline, configurable between 0.05 and 10 seconds.
Cancelled/time-limited checks do not expose exception text or connection URLs. PostgreSQL
connections and Redis connections are bounded; RabbitMQ uses a short-lived connection per probe.
Application lifespan owns and closes clients. No dependency I/O runs at import time.

JSON logs contain UTC timestamp, level, logger, an allowlisted event, and optional generated
request ID, HTTP status and duration. Request bodies, headers, query strings, SQL and raw
exception text are omitted. Third-party free-form messages become `library_log`; this trades
diagnostic detail for avoiding accidental secret disclosure. Phase 08 can add carefully
reviewed structured diagnostics. Uvicorn access logging is disabled. Request IDs are generated
server-side, and responses include `X-Request-ID`, `Cache-Control: no-store`, and `nosniff`.

Settings use the `TASKFLOWX_` prefix and load `.env` from the working directory. Host commands
explicitly load the root file via `uv --env-file`. CORS accepts only configured explicit origins;
production mode hides OpenAPI/docs. This foundation has **no authentication** and is intended
for local development. Production hardening, TLS, RBAC, limits, metrics and deployment arrive
in their specified phases. Local Redis has no password and is bound to loopback only.

## Dependencies and reproducibility

`backend/uv.lock` locks the full Python dependency graph. `backend/requirements.lock` is the
hashed runtime export used by Docker's `pip install --require-hashes`. The Python image uses
3.12; host checks used 3.14. Dependencies include FastAPI/Pydantic, SQLAlchemy with psycopg's
async driver, aio-pika, Redis and Alembic. They were resolved together and exercised by the
available tests; no cross-platform runtime claim is made from lock resolution alone.

`frontend/package-lock.json` locks React 19, TypeScript, Vite, Tailwind, Vitest and development
tools; direct dependencies are exact versions. Docker base/service images are pinned by
registry manifest digest. Their manifests were verified, but images were not built or run here.
Pinning does not substitute for ongoing dependency/security updates.

To deliberately refresh dependencies, review changes and rerun checks:

```sh
cd backend
uv lock --upgrade
uv sync --locked
uv export --locked --no-dev --no-emit-project --format requirements-txt --output-file requirements.lock
cd ../frontend
npm outdated
```

Use explicit reviewed npm updates and commit both manifest and lockfile. Do not delete locks
as a troubleshooting step. The latest resolved Starlette currently emits a TestClient/httpx
deprecation warning; it does not fail the reported tests.

## Current tree and next checkpoint

```text
TaskFlowX/
  README.md, MASTER_PROMPT.md, .env.example, .gitignore, Makefile, compose.yaml
  docs/                  original specifications + IMPLEMENTATION_STATUS.md
  backend/
    app/main.py          FastAPI factory, lifespan, health routes, request metadata
    app/core/            settings, logging, health probes, deferred-process helper
    app/{scheduler,messaging,worker,events}/  explicit future-phase entrypoints
    migrations/          Alembic environment/template; no domain revisions yet
    tests/{unit,integration}/
    Dockerfile, pyproject.toml, uv.lock, requirements.lock, alembic.ini
  frontend/
    src/{api,tests}/      live health client and component tests
    src/App.tsx, src/main.tsx, src/styles.css
    Dockerfile, nginx.conf, package.json, package-lock.json, tool configuration
  scripts/               init_env.py and health-only smoke_test.py
```

The full tree in `docs/02_PROJECT_TREE.md` is the target, not a completed-file checklist.
No empty model/API modules, fabricated dashboard features, Kubernetes manifests or CI jobs
were added ahead of their phases. To inspect deferred entrypoints, run
`python -m app.scheduler.main`, `python -m app.messaging.dispatcher`,
`python -m app.worker.main` or `python -m app.events.relay` from the backend environment;
each exits 2 with the appropriate phase reference. They are not Compose services yet.

Next: Phase 04, PostgreSQL models and migrations. This delivery stops at the Phase 03 checkpoint.

Implementation references: [FastAPI lifespan](https://fastapi.tiangolo.com/advanced/events/),
[Vite setup](https://vite.dev/guide/), and
[Compose startup dependencies](https://docs.docker.com/compose/how-tos/startup-order/).
