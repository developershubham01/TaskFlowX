# TaskFlowX WebSocket Client

The frontend WebSocket client (`frontend/src/lib/wsClient.ts` and `frontend/src/hooks/useWebSocketStream.ts`) connects to FastAPI WebSocket endpoints using single-use tickets and per-stream sequence cursors.

## Reconnection & Replay Flow

```mermaid
sequenceDiagram
    participant UI as ManagedWebSocket
    participant API as FastAPI REST
    participant WS as FastAPI WS

    UI->>API: POST /api/v1/ws/tickets (scope, resource_id)
    API-->>UI: {ticket, expires_in_seconds: 30}
    UI->>WS: Connect ?ticket=...&after_seq=lastSeq
    WS-->>UI: Replay events > lastSeq + live frames
    Note over UI,WS: On disconnect: exponential backoff + jitter
    UI->>API: Mint fresh single-use ticket
    UI->>WS: Reconnect ?ticket=new&after_seq=lastSeq
    UI->>UI: Trigger onResync() snapshot refresh
```

## Features

- Fresh single-use ticket minted before every connect/reconnect.
- Per-stream `lastSeq` cursor tracking and deduplication (`frame.sequence <= lastSeq`).
- Exponential backoff with random jitter (capped at 30s), stopping on `1008` policy/auth closes.
- Clean teardown in `useWebSocketStream` `useEffect` cleanup so React 19 StrictMode remounts do not leak sockets.
