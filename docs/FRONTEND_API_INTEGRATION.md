# TaskFlowX Frontend API Integration

All HTTP requests flow through `frontend/src/api/client.ts` (`apiRequest<T>`) and `frontend/src/api/endpoints.ts`.

```mermaid
flowchart TD
    CALL["Component / Query"] --> REQ["apiRequest(path, options)"]
    REQ -->|"Attach Bearer JWT + Timeout"| FETCH["Same-origin fetch (/api/v1/*)"]
    FETCH -->|"200 / 201 / 204"| OK["Typed Response <T>"]
    FETCH -->|"401 Unauthorized"| REF["Single-flight refreshAccessToken()"]
    REF -->|"Success"| FETCH
    REF -->|"Failure"| EXP["markSessionExpired() -> /session-expired"]
    FETCH -->|"403 / 404 / 409 / 429"| ERR["Normalized ApiError"]
```

- **Same-Origin Proxy**: Nginx (`frontend/nginx.conf`) proxies `/api/`, `/api/v1/ws/`, and `/health/` to `api:8000` using dynamic Docker DNS (`127.0.0.11`).
- **Idempotency**: Run creation (`runsApi.create`) sends a unique `Idempotency-Key` header per trigger.
- **Zero `any`**: All request and response types are strictly typed in `frontend/src/types/api.ts`.
