# Workspace RBAC Permission Matrix

Authorization is enforced at both the **FastAPI dependency layer** and the **service layer**, scoped strictly to `workspace_id`.

## Authorization Flow

```mermaid
flowchart TD
  REQ[HTTP Request + Bearer JWT] --> JWT[Decode & Validate JWT]
  JWT -->|Invalid/Expired| E401[401 Unauthorized]
  JWT -->|Valid user_id| USER[Load Active User]
  USER -->|Inactive/Missing| E401
  USER --> RES[Resolve target workspace_id from path or resource]
  RES -->|Resource missing| E404[404 Not Found]
  RES --> MEM[Lookup workspace_memberships + roles]
  MEM -->|Not a member / archived WS| E403[403 Forbidden]
  MEM --> PERM{Role has required Permission?}
  PERM -->|No| E403
  PERM -->|Yes| SVC[Execute Service Operation + AuditLog]
```

## Permission Matrix

| Permission | `owner` | `admin` | `developer` | `viewer` |
|---|:---:|:---:|:---:|:---:|
| `workspace:read` | Yes | Yes | Yes | Yes |
| `workspace:update` | Yes | Yes | No | No |
| `workspace:delete` (archive) | Yes | No | No | No |
| `members:read` | Yes | Yes | Yes | Yes |
| `members:manage` | Yes | Yes* | No | No |
| `workflows:read` | Yes | Yes | Yes | Yes |
| `workflows:write` | Yes | Yes | Yes | No |
| `workflows:publish` | Yes | Yes | Yes | No |
| `workflows:delete` | Yes | Yes | No | No |
| `runs:read` | Yes | Yes | Yes | Yes |
| `runs:create` | Yes | Yes | Yes | No |
| `runs:cancel` | Yes | Yes | Yes | No |
| `schedules:read` | Yes | Yes | Yes | Yes |
| `schedules:manage` | Yes | Yes | Yes | No |
| `logs:read` | Yes | Yes | Yes | Yes |
| `audit:read` | Yes | Yes | No | No |

\* `admin` cannot assign, modify, or remove `owner` memberships. Users cannot elevate their own role, and the last `owner` of a workspace cannot be removed or demoted (`409 Conflict`).
