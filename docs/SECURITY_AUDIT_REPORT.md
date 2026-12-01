# Security Audit Report — Phase 10

**Audit Date**: 2026-12-01  
**Target**: Local TaskFlowX stack (`backend/app`, `frontend/`)

## 1. Automated Scanner Results

| Tool | Scope | Result | Artifact |
|---|---|---|---|
| **Bandit 1.9.4** | `backend/app` (8,625 LOC) | **0 High**, 4 Medium (`B104`), 35 Low | `reports/security/bandit.json` |
| **pip-audit** | Backend `.venv` dependencies | **0 known vulnerabilities** | `reports/security/pip_audit.json` |
| **npm audit** (`--omit=dev`) | Frontend production dependencies | **0 vulnerabilities** | `reports/security/npm_audit.json` |
| **Gitleaks** | Secret scanning | **NOT RUN** (binary not installed on host) | — |
| **Trivy** | Container image vulnerability scan | **NOT RUN** (binary not installed on host) | — |

## 2. Bandit Medium Findings Analysis

- **B104 (`hardcoded_bind_all_interfaces`)** in `app/events/relay.py:268`, `app/messaging/dispatcher.py:321`, `app/scheduler/main.py:72`, `app/worker/main.py:90`:
  - Internal health-check HTTP servers bind to `0.0.0.0` inside Docker containers so Docker healthchecks can reach them.
  - None of these ports (`8001`–`8004`) are published to the host in `compose.yaml`.

## 3. Verified Security Controls

- **Auth Rate Limiting**: Redis-backed sliding-window limiter with TTL-aware `InMemoryRateLimiterBackend` fallback on Redis outage (verified in `test_phase10_properties_and_security.py` and observed returning HTTP `429` during burst load).
- **Request Body Size Limit**: `max_request_body_bytes` (1 MiB default) middleware returns HTTP `413` for oversized requests.
- **JWT & Refresh Rotation**: Short-lived access tokens in memory, HttpOnly refresh cookies with token rotation, CSRF header check on logout.
- **Production Config Guard**: `Settings.validate_production_security()` rejects default dev JWT secret and `cookie_secure=False` when `TASKFLOWX_ENVIRONMENT=production`.
- **Workspace & User Isolation**: Cross-user notification read/list isolation (`404`) and cross-workspace analytics/run isolation (`403`) verified by integration tests.
- **XSS & Log Redaction**: Logs rendered as plain text in `LiveLogViewer.tsx`; sensitive keys (`password`, `access_token`, `api_key`) redacted in `sanitize_payload()` (verified with Hypothesis property tests).
