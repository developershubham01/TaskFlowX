# TaskFlowX Frontend Architecture

The TaskFlowX frontend (`frontend/`) is a React 19 + TypeScript + Vite 8 + Tailwind CSS v4 single-page application served behind Nginx (`frontend/nginx.conf`) on port `5173`.

## High-Level Architecture

```mermaid
flowchart TB
    BROWSER["Browser Client (:5173)"] --> NGINX["Nginx Static + Reverse Proxy"]
    NGINX -->|"Static SPA bundle"| DIST["Vite Production Build (dist/)"]
    NGINX -->|"/api/* & /health/*"| API["FastAPI Backend (:8000)"]
    NGINX -->|"/api/v1/ws/* (Upgrade)"| WS["FastAPI WebSocket Server"]

    subgraph React App
        ROUTER["React Router v7 (Lazy Routes)"]
        TQ["TanStack Query v5 (Server State)"]
        ZUSTAND["Zustand Stores (Auth, UI, Notifications)"]
        RF["React Flow (@xyflow/react + dagre)"]
        RECHARTS["Recharts Analytics"]
        WSCLIENT["ManagedWebSocket Client"]
    end
```

## Directory Structure (`frontend/src/`)

- `api/`: `client.ts` (Fetch client, single-flight refresh, error normalization) and `endpoints.ts` (typed REST + WS ticket helpers).
- `components/`: `AppShell.tsx`, `BrandLogo.tsx`, `DagNodeCard.tsx`, `ExecutionTimeline.tsx`, `LiveLogViewer.tsx`, `StatusBadge.tsx`, `ConfirmDialog.tsx`, `ToastProvider.tsx`.
- `hooks/`: `useWorkspace.ts`, `useWebSocketStream.ts`.
- `lib/`: `dag.ts` (validation + dagre layout), `rbac.ts` (workspace permission matrix), `cron.ts`, `wsClient.ts`.
- `pages/`: Lazy-loaded pages for Overview, Workflows, Workflow Builder, Executions, Run Detail, Schedules, Workers, Queues, Analytics, Logs, System Monitoring, Audit Logs, Team Management, Settings, Profile, and Auth.
- `stores/`: `authStore.ts`, `uiStore.ts`, `notificationStore.ts`.
- `types/api.ts`: Strict TypeScript contracts aligned with FastAPI Pydantic schemas.
