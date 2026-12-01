# 05 — FastAPI, JWT and workflow REST API

## API contract (prefix `/api/v1`)
| Method | Path | Purpose |
|---|---|---|
| POST | /auth/register, /auth/login | create account and authenticate |
| POST | /auth/refresh, /auth/logout | rotate/revoke refresh session |
| GET | /auth/me | current user |
| GET/POST | /workspaces | list/create permitted workspaces |
| PUT | /workspaces/{w}/members/{user} | manage membership and role |
| GET/POST | /workspaces/{w}/workflows | list/create |
| GET/PUT | /workspaces/{w}/workflows/{id} | inspect/update draft |
| POST | /workspaces/{w}/workflows/{id}/publish | validate and publish immutable version |
| GET | /workspaces/{w}/workflows/{id}/versions | list versions |
| POST | /workspaces/{w}/runs | trigger published version; Idempotency-Key |
| GET | /workspaces/{w}/runs/{id} | inspect run and task states |
| POST | /workspaces/{w}/runs/{id}/cancel | request cancellation |
| GET | /workspaces/{w}/runs | paginated run history |
| GET/POST | /workspaces/{w}/schedules | list/create |
| PATCH/DELETE | /workspaces/{w}/schedules/{id} | edit/disable/delete future schedule |
| GET | /workspaces/{w}/runs/{id}/events | ordered replay with after_seq |
| GET | /workspaces/{w}/task-types | registered task schemas |

Implement routers, Pydantic schemas, dependency-injected auth and services. Hash passwords with Argon2id; short-lived signed JWT access tokens, validate issuer/audience/expiry/algorithm. Rotate hashed refresh tokens, revoke on reuse; use secure HttpOnly cookie for refresh in browser and CSRF protection as appropriate; access token in memory. Local development cookie settings must be clearly distinct from HTTPS production settings. Restrict CORS. Authorize every object by workspace and membership; never trust workspace IDs or roles from request bodies. Return safe errors, validate graph and task schemas, enforce resource bounds and pagination. Optimistic draft revisions prevent lost updates. Manual idempotency key replay returns existing run for identical input; conflicting payload returns 409.

## Acceptance
OpenAPI docs work; valid login and token rotation; role permission tests; foreign workspace IDs rejected; published definition immutable; idempotent trigger and cycle rejection tested. Coordinate DAG validator implementation with phase 06; do not expose unvalidated publish.

## Prompt
Implement phase 05 with secure defaults, real database-backed endpoints and API tests. Report actual tests and any temporary development-only decisions.

---

## Implemented in Phase 05

- **API Reference**: [API_REFERENCE.md](API_REFERENCE.md) (27 OpenAPI paths under `/api/v1` + `/health/*`).
- **Authentication & Refresh Rotation**: [AUTHENTICATION_FLOW.md](AUTHENTICATION_FLOW.md) — `scrypt` password hashing, HS256 JWT access tokens, `refresh_sessions` table (`8de2f4ef95a2`) with family-level reuse detection, HttpOnly refresh cookie + `X-CSRF-Token` double-submit protection, and Redis rate limiting.
- **Workspace RBAC**: [RBAC_PERMISSION_MATRIX.md](RBAC_PERMISSION_MATRIX.md) — `owner`, `admin`, `developer`, `viewer` roles with last-owner protection and privilege escalation checks.
- **Testing Guide**: [API_TESTING_GUIDE.md](API_TESTING_GUIDE.md) — Swagger UI, PowerShell, and `curl` examples.
