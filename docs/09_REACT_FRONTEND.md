# 09 — React workflow builder and dashboard

## Implement
React + TypeScript + Vite, React Router, a maintained DAG editor library such as React Flow, query/cache library and accessible component styling. Keep frontend types aligned with API OpenAPI. Use responsive layout, keyboard accessible controls, focus states and clear loading/error/empty states.

Pages: login/register, workspace selector, workflow list, visual drag/drop DAG editor (node types, edges, input form, priority, timeout, retry), publish/version history, manual run trigger, cron schedule management, live run detail (node state, timeline, attempts, error summary, cancel), worker health and analytics. Add server endpoints for workspace-scoped worker summary if needed; avoid exposing other tenants' task data. Viewer/Operator/Admin controls match API permissions; server remains authoritative.

Use server-side graph validation and draft revision conflicts; show cycle/invalid-edge errors before publish. WebSocket reconnect with exponential backoff, cursor replay and polling fallback; clean up connections. Access token in memory; refresh through secure cookie flow; no secrets in frontend env variables. Provide accessible status labels, not only colors.

## Acceptance
Create/publish DAG through UI; trigger demo, observe branches in real time; reload/reconnect and recover; cancel a run; schedule a run; role-specific actions hidden/disabled and API rejects unauthorized actions. Frontend unit tests and Playwright happy-path run.

## Prompt
Implement phase 09 using the existing API contracts. Build a functional dashboard rather than static mock UI. Verify with tests and document any incomplete features.
