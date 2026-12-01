# Authentication & Refresh Rotation Flow

TaskFlowX uses short-lived **HS256 JWT access tokens** (`15m` default) paired with high-entropy **rotating opaque refresh tokens** (`7d` default). Only SHA-256 hashes of refresh tokens are persisted in `refresh_sessions`.

## Sequence Diagram

```mermaid
sequenceDiagram
  autonumber
  participant C as Client (Browser / CLI)
  participant R as Redis Rate Limiter
  participant A as FastAPI Auth Router
  participant DB as PostgreSQL

  C->>A: POST /api/v1/auth/login (email, password)
  A->>R: INCR rl:auth_login:{ip}:{email}
  alt Limit exceeded
    R-->>A: count > max_attempts
    A-->>C: 429 Too Many Requests (Retry-After)
  else Allowed
    A->>DB: SELECT user WHERE email = :email
    A->>A: Constant-time scrypt password verification
    A->>DB: INSERT refresh_sessions (family_id, token_hash) + audit_logs
    A-->>C: 200 OK (access_token + HttpOnly refresh cookie + CSRF cookie)
  end

  C->>A: POST /api/v1/auth/refresh (refresh_token or Cookie + X-CSRF-Token)
  A->>DB: SELECT refresh_sessions WHERE token_hash = sha256(token) FOR UPDATE
  alt Token already revoked (Reuse Detected!)
    A->>DB: UPDATE refresh_sessions SET revoked_at=now WHERE family_id=:fam
    A->>DB: INSERT audit_logs (refresh_token_reuse_detected)
    A-->>C: 401 Unauthorized (entire session family revoked)
  else Valid active session
    A->>DB: INSERT new refresh_session (same family_id) + revoke old session
    A-->>C: 200 OK (new access_token + rotated refresh_token)
  end
```

## Security Controls
- **Password hashing**: Per-password 16-byte random salt with `scrypt` (`N=16384, r=8, p=1`).
- **JWT validation**: Enforces `HS256`, `exp`, `iss`, `aud`, `sub`, `iat`, and `typ="access"`.
- **Browser cookies**: `taskflowx_refresh` is `HttpOnly`, `SameSite=Lax`, scoped to `/api/v1/auth`, and `Secure=True` in production. Cookie-based `/refresh` and `/logout` require matching `X-CSRF-Token` against `taskflowx_csrf`.
- **Account enumeration protection**: Unknown email, inactive account, and wrong password all return `401 Invalid email or password`.
