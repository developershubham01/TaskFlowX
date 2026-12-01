# Transactional Outbox Dispatcher

The Outbox Dispatcher (`backend/app/messaging/dispatcher.py`) bridges PostgreSQL and RabbitMQ without holding database transactions open during network I/O.

## Dispatcher Lifecycle

```mermaid
flowchart TD
  A[Short DB TX: SELECT PENDING or expired CLAIMED FOR UPDATE SKIP LOCKED] --> B[Set status=CLAIMED, claim_owner, claim_expires_at]
  B --> C[Commit TX & release DB lock]
  C --> D[Validate OutboxDispatchMessage schema]
  D -->|Invalid| DLQ[Short DB TX: status=FAILED + DeadLetterEvent + publish DLQ]
  D -->|Valid| PUB[Publish to RabbitMQ with publisher_confirms + mandatory=True]
  PUB -->|Confirmed| OK[Short DB TX: status=PUBLISHED, published_at=now]
  PUB -->|Broker Error| RETRY[Short DB TX: status=PENDING, available_at=now + 2^attempts]
```

## Crash Window & At-Least-Once Guarantee
If the dispatcher crashes **after** RabbitMQ confirms publication and **before** Step 3 updates `status = PUBLISHED`, `claim_expires_at` expires and another dispatcher re-publishes the message. Workers handle duplicate deliveries idempotently using `(task_run_id, dispatch_attempt)`.
