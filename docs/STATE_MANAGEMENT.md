# TaskFlowX State Management

TaskFlowX separates **server state** (TanStack Query), **session/UI state** (Zustand), and **ephemeral form state** (React Hook Form).

```mermaid
flowchart LR
    API["FastAPI REST + WS"] -->|"Queries & Invalidations"| TQ["TanStack Query\n(Workflows, Runs, Schedules, Monitoring)"]
    API -->|"Auth & Live Events"| ZU["Zustand Stores\n(authStore, uiStore, notificationStore)"]
    FORM["React Hook Form + Zod"] -->|"Mutations"| API
```

- **`authStore.ts`**: Holds user profile, initialization flag, session-expired flag, active workspace ID, and active workspace role. Access tokens stay in module memory (`client.ts`).
- **`uiStore.ts`**: Persists non-sensitive preferences (`theme`, `sidebarCollapsed`, `autoRefreshSeconds`) in `localStorage`.
- **`notificationStore.ts`**: Session-local activity feed fed by workspace WebSocket events with deduplication (`MAX_NOTIFICATIONS = 50`).
