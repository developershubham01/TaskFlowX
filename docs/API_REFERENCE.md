# TaskFlowX API Reference (`/api/v1`)

Interactive OpenAPI documentation is available at `http://127.0.0.1:8000/docs` (Swagger UI) and `http://127.0.0.1:8000/redoc` (ReDoc) in non-production environments.

## Health Endpoints
| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/health/live` | None | Process liveness probe (`{"status":"alive"}`) |
| `GET` | `/health/ready` | None | Concurrent PostgreSQL, RabbitMQ, and Redis readiness probe |

## Authentication (`/api/v1/auth`)
| Method | Path | Auth | Description |
|---|---|---|---|
| `POST` | `/api/v1/auth/register` | None | Register user, issue JWT + rotating refresh session |
| `POST` | `/api/v1/auth/login` | None | Authenticate with email/password (Redis rate-limited) |
| `POST` | `/api/v1/auth/refresh` | Refresh token / Cookie+CSRF | Rotate refresh token and issue new access token |
| `POST` | `/api/v1/auth/logout` | Refresh token / Cookie+CSRF | Revoke refresh session family and clear cookies |
| `GET` | `/api/v1/auth/me` | Bearer JWT | Return current authenticated user profile |
| `POST` | `/api/v1/auth/change-password` | Bearer JWT | Verify current password, update hash, revoke all sessions |

## Workspaces & Memberships (`/api/v1/workspaces`)
| Method | Path | Permission | Description |
|---|---|---|---|
| `POST` | `/api/v1/workspaces` | Authenticated | Create workspace; creator becomes `owner` |
| `GET` | `/api/v1/workspaces` | Authenticated | List active workspaces where user is a member |
| `GET` | `/api/v1/workspaces/{workspace_id}` | `workspace:read` | Get workspace details |
| `PATCH` | `/api/v1/workspaces/{workspace_id}` | `workspace:update` | Update workspace name/description |
| `DELETE` | `/api/v1/workspaces/{workspace_id}` | `workspace:delete` | Archive workspace (409 if active runs exist) |
| `GET` | `/api/v1/workspaces/{workspace_id}/members` | `members:read` | List workspace members and roles |
| `POST` | `/api/v1/workspaces/{workspace_id}/members` | `members:manage` | Add member by `user_id` or `email` |
| `PATCH` | `/api/v1/workspaces/{workspace_id}/members/{user_id}` | `members:manage` | Update member role (protects last owner) |
| `DELETE` | `/api/v1/workspaces/{workspace_id}/members/{user_id}` | `members:manage` | Remove member (protects last owner) |

## Workflows & Versions (`/api/v1`)
| Method | Path | Permission | Description |
|---|---|---|---|
| `POST` | `/api/v1/workspaces/{workspace_id}/workflows` | `workflows:write` (+`publish`) | Create draft workflow (optionally publish v1) |
| `GET` | `/api/v1/workspaces/{workspace_id}/workflows` | `workflows:read` | List workflows (filter, search, sort, paginate) |
| `GET` | `/api/v1/workflows/{workflow_id}` | `workflows:read` | Get workflow draft |
| `PATCH` | `/api/v1/workflows/{workflow_id}` | `workflows:write` | Update draft with optimistic `expected_lock_version` |
| `DELETE` | `/api/v1/workflows/{workflow_id}` | `workflows:delete` | Soft-archive workflow |
| `POST` | `/api/v1/workflows/{workflow_id}/validate` | `workflows:read` | Validate draft DAG via Kahn's topological sort |
| `POST` | `/api/v1/workflows/{workflow_id}/publish` | `workflows:publish` | Publish immutable version snapshot + checksum |
| `GET` | `/api/v1/workflows/{workflow_id}/versions` | `workflows:read` | List published versions |
| `GET` | `/api/v1/workflows/{workflow_id}/versions/{version_id}` | `workflows:read` | Get version with task definitions and dependencies |

## Workflow Execution Requests (`/api/v1`)
| Method | Path | Permission | Description |
|---|---|---|---|
| `POST` | `/api/v1/workflows/{workflow_id}/runs` | `runs:create` | Create `PENDING` run + `PENDING` task runs (`Idempotency-Key` supported) |
| `GET` | `/api/v1/workspaces/{workspace_id}/runs` | `runs:read` | List paginated runs across a workspace (`state`, `workflow_id`, `trigger_type`) |
| `GET` | `/api/v1/workflows/{workflow_id}/runs` | `runs:read` | List runs for a workflow |
| `GET` | `/api/v1/runs/{run_id}` | `runs:read` | Inspect run and task run states |
| `GET` | `/api/v1/runs/{run_id}/tasks` | `runs:read` | List task runs for a run |
| `GET` | `/api/v1/runs/{run_id}/attempts` | `runs:read` | List task attempts with worker IDs and timestamps |
| `GET` | `/api/v1/runs/{run_id}/logs` | `logs:read` | List ordered execution logs (`after_seq`, `level`, `search`, `limit`) |
| `GET` | `/api/v1/runs/{run_id}/events` | `runs:read` | Replay durable lifecycle events (`after_seq`, `limit`) |
| `GET` | `/api/v1/runs/{run_id}/snapshot` | `runs:read` | Get consistent run + task runs snapshot with `last_event_seq` |
| `POST` | `/api/v1/runs/{run_id}/cancel` | `runs:cancel` | Request cancellation of non-terminal run |

## Cron Schedules (`/api/v1`)
| Method | Path | Permission | Description |
|---|---|---|---|
| `GET` | `/api/v1/task-types` | Authenticated | List allowlisted registered task types with input/output JSON schemas |
| `POST` | `/api/v1/workflows/{workflow_id}/schedules` | `schedules:manage` | Create cron schedule with IANA timezone |
| `GET` | `/api/v1/workspaces/{workspace_id}/schedules` | `schedules:read` | List all schedules in a workspace |
| `GET` | `/api/v1/workspaces/{workspace_id}/audit-logs` | `audit:read` | Paginated workspace-scoped audit logs |
| `GET` | `/api/v1/workflows/{workflow_id}/schedules` | `schedules:read` | List schedules for a workflow |
| `PATCH` | `/api/v1/schedules/{schedule_id}` | `schedules:manage` | Update schedule with optimistic locking |
| `DELETE` | `/api/v1/schedules/{schedule_id}` | `schedules:manage` | Delete schedule |
| `POST` | `/api/v1/schedules/{schedule_id}/pause` | `schedules:manage` | Pause schedule (`enabled=false`, clears `next_fire_at`) |
| `POST` | `/api/v1/schedules/{schedule_id}/resume` | `schedules:manage` | Resume schedule (`enabled=true`, recomputes `next_fire_at`) |

## Real-Time Monitoring & WebSocket (`/api/v1`)
| Method / Protocol | Path | Auth / Permission | Description |
|---|---|---|---|
| `GET` | `/metrics` | None (internal scrape) | Prometheus exposition format metrics for the API process |
| `GET` | `/api/v1/monitoring/overview` | Bearer JWT | Workspace-scoped run and task counts across accessible workspaces |
| `GET` | `/api/v1/monitoring/workspaces/{workspace_id}` | `workspace:read` | Active workflow count, run counts by state, and success rate |
| `GET` | `/api/v1/monitoring/workers` | Admin / Owner | Active and historical worker instances, concurrency, and heartbeats |
| `GET` | `/api/v1/monitoring/queues` | Admin / Owner | Queued task counts grouped by priority |
| `GET` | `/api/v1/monitoring/scheduler` | Admin / Owner | Scheduler heartbeats, active runs, and enabled schedules |
| `GET` | `/api/v1/monitoring/dispatcher` | Admin / Owner | Outbox event backlog (`PENDING`, `PROCESSING`, `DEAD`) |
| `POST` | `/api/v1/ws/tickets` | Bearer JWT + scope RBAC | Issue single-use Redis-backed WebSocket ticket (30s TTL) |
| `WS` | `/api/v1/ws/workspaces/{workspace_id}?ticket=...&after_seq=...` | Single-use WS ticket | Live workspace-scoped workflow & task lifecycle events with DB replay |
| `WS` | `/api/v1/ws/runs/{run_id}?ticket=...&after_seq=...` | Single-use WS ticket | Live run-scoped lifecycle events with DB replay |
| `WS` | `/api/v1/ws/runs/{run_id}/logs?ticket=...&after_seq=...` | Single-use WS ticket | Live run-scoped task log stream (`task.log`) with DB replay |
| `WS` | `/api/v1/ws/workers?ticket=...&after_seq=...` | Single-use WS ticket (Admin/Owner) | Live worker fleet heartbeats and status changes |
