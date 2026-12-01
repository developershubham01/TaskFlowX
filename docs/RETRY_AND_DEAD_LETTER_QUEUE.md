# Retry Lifecycle & Dead-Letter Queue

## Retry Lifecycle

```mermaid
flowchart TD
  FAIL[Task Execution Fails / Times Out] --> CLASS{Retryable & attempts < max_attempts?}
  CLASS -->|Yes| RW[Worker commits RETRY_WAIT + next_retry_at + ACK]
  RW --> SCH[Scheduler polls due RETRY_WAIT -> QUEUED + Outbox]
  SCH --> DISP[Dispatcher publishes attempt N+1]
  CLASS -->|No / Exhausted| TERM[Worker commits FAILED + ACK]
```

## Dead-Letter Queue (`taskflowx.tasks.dead` + `dead_letter_events`)
- **Broker-Level Poison Messages**: Malformed JSON, invalid `OutboxDispatchMessage` schemas, unsupported `schema_version`, or unroutable topics are persisted in `dead_letter_events` and routed to `taskflowx.tasks.dead` via `taskflowx.dlx`.
- **No Automatic DLQ Replay**: Poison messages are never auto-replayed to avoid infinite loops.
