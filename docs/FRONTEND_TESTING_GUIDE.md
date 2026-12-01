# TaskFlowX Frontend Testing Guide

## Unit & Component Tests (Vitest + React Testing Library)

Located in `frontend/src/tests/`:
- `App.test.tsx`: Auth bootstrap, unauthenticated redirect, and session restoration.
- `authAndApi.test.tsx`: Single-flight 401 refresh, HTTP error normalization, login validation, registration password strength.
- `dag.test.ts`: Kahn's cycle detection, self-dependency/duplicate edge rejection, and `dagre` auto-layout.
- `rbac.test.ts`: Role permissions matrix and cron expression helper.
- `wsClient.test.ts`: Single-use ticket minting, ping ignoring, sequence cursor tracking, and deduplication.
- `components.test.tsx`: Accessible `StatusBadge` and XSS-safe `LiveLogViewer`.

## PowerShell Commands

```powershell
cd frontend
npm run lint
npm run build
npm test
npx playwright test
```
