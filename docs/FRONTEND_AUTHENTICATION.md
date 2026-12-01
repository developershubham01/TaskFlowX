# TaskFlowX Frontend Authentication

Authentication (`frontend/src/api/client.ts`, `frontend/src/stores/authStore.ts`, `frontend/src/App.tsx`) keeps JWT access tokens **in memory only** and relies on HttpOnly refresh cookies + CSRF double-submit validation.

## Token & Refresh Flow

```mermaid
sequenceDiagram
    participant App as React App
    participant Mem as In-Memory Token
    participant API as FastAPI /api/v1/auth

    App->>API: POST /auth/refresh (Cookie + X-CSRF-Token)
    alt Refresh cookie valid
        API-->>App: 200 {access_token, user}
        App->>Mem: Store access_token in memory
        App->>API: GET /auth/me (Authorization: Bearer)
    else No/expired cookie
        App-->>App: Redirect to /login
    end

    Note over App,API: Concurrent 401 responses coalesce into one single-flight refresh
```

## Security Guarantees

- Access tokens are never written to `localStorage` or `sessionStorage`.
- Refresh tokens are HttpOnly cookies (`taskflowx_refresh`); `refreshAccessToken()` reads `taskflowx_csrf` and sends `X-CSRF-Token`.
- Concurrent `401` responses share a single `refreshInFlight` promise; if refresh fails, `markSessionExpired()` clears cached state and redirects to `/session-expired`.
