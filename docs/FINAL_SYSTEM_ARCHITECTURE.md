# TaskFlowX — Final System Architecture

## 1. System Context Diagram

```mermaid
flowchart LR
  User["Engineer / Operator (Browser)"] -->|HTTPS / WSS| Frontend["React 19 + Nginx SPA"]
  Client["API / CI Client"] -->|REST JSON| API["FastAPI Control Plane"]
  Frontend -->|/api/v1 & /ws| API
  API --> PG[("PostgreSQL 17 (Authoritative State)")]
  API --> Redis[("Redis 8 (Rate Limit, Tickets, Pub/Sub)")]
  Scheduler["Scheduler Service"] --> PG
  Dispatcher["Outbox Dispatcher"] --> PG
  Dispatcher -->|AMQP 0-9-1| RMQ["RabbitMQ 4 (Priority + DLX)"]
  RMQ --> Workers["Distributed Python Workers (1..N)"]
  Workers --> PG
  Relay["Event Relay"] --> PG
  Relay --> Redis
  API -->|Prometheus /metrics| Prom["Prometheus + Alertmanager + Grafana"]
  Containers["All Services"] --> Alloy["Grafana Alloy -> Loki"]
```

## 2. Component Architecture Diagram

```mermaid
flowchart TB
  subgraph Edge["Edge & UI"]
    SPA["React 19 + Vite + React Flow + Zustand + TanStack Query"]
    NGX["Nginx Unprivileged (Reverse Proxy + CoreDNS Resolver)"]
  end
  subgraph Control["Control Plane (FastAPI)"]
    Auth["JWT + Refresh Rotation + RBAC"]
    WF["Workflows & DAG Validation O(V+E)"]
    Runs["Runs, Attempts, Logs, Analytics, Notifications"]
    WS["WebSocket Hub (Ticket Auth + Sequence Replay)"]
  end
  subgraph Async["Execution Plane"]
    Sched["Cron & Dependency Scheduler"]
    Outbox["Transactional Outbox Dispatcher"]
    Rel["Durable Event Relay"]
    W1["Worker 1..N (Thread/Process Executor + Lease Heartbeat)"]
  end
  subgraph Data["Data & Observability"]
    PG[("PostgreSQL (24 Tables)")]
    RMQ[("RabbitMQ (taskflowx.tasks / dlx)")]
    RED[("Redis 8")]
    MON["Prometheus / Grafana / Alertmanager / Loki / Alloy"]
  end
  SPA --> NGX --> Control
  Control --> PG
  Control --> RED
  Sched --> PG
  Outbox --> PG
  Outbox --> RMQ
  RMQ --> W1
  W1 --> PG
  Rel --> PG
  Rel --> RED
  MON -.-> Control
  MON -.-> Async
```

## 3. Database ER Diagram (Core Domain)

```mermaid
erDiagram
  USERS ||--o{ REFRESH_SESSIONS : has
  USERS ||--o{ WORKSPACE_MEMBERS : joins
  WORKSPACES ||--o{ WORKSPACE_MEMBERS : contains
  WORKSPACES ||--o{ WORKFLOWS : owns
  WORKFLOWS ||--o{ WORKFLOW_VERSIONS : versions
  WORKFLOWS ||--o{ SCHEDULES : schedules
  WORKFLOW_VERSIONS ||--o{ WORKFLOW_NODES : defines
  WORKFLOW_VERSIONS ||--o{ WORKFLOW_EDGES : connects
  WORKFLOW_VERSIONS ||--o{ WORKFLOW_RUNS : executes
  WORKFLOW_RUNS ||--o{ TASK_RUNS : contains
  TASK_RUNS ||--o{ TASK_ATTEMPTS : attempts
  WORKFLOW_RUNS ||--o{ TASK_EXECUTION_LOGS : logs
  WORKFLOW_RUNS ||--o{ EXECUTION_EVENTS : emits
  TASK_RUNS ||--o{ OUTBOX_MESSAGES : enqueues
  WORKFLOWS ||--o{ NOTIFICATIONS : triggers
  WORKSPACES ||--o{ AUDIT_LOGS : records
```

## 4. Workflow Execution Sequence Diagram

```mermaid
sequenceDiagram
  autonumber
  participant U as User / UI
  participant API as FastAPI API
  participant PG as PostgreSQL
  participant Disp as Outbox Dispatcher
  participant RMQ as RabbitMQ
  participant W as Worker
  participant Rel as Event Relay
  participant Red as Redis Pub/Sub

  U->>API: POST /api/v1/workflows/{id}/runs (Idempotency-Key)
  API->>PG: Insert WorkflowRun, root TaskRuns, OutboxMessages, ExecutionEvents
  API-->>U: 201 Created (run_id)
  Disp->>PG: Poll PENDING outbox_messages (FOR UPDATE SKIP LOCKED)
  Disp->>RMQ: Publish task message (priority, task_run_id, attempt_number)
  Disp->>PG: Mark outbox PUBLISHED
  RMQ->>W: Deliver task message
  W->>PG: Acquire TaskAttempt + lease_expires_at + fence_token
  W->>W: Execute allowlisted Python task
  W->>PG: Fenced commit (WHERE fence_token = :token) + enqueue downstream TaskRuns & OutboxMessages
  Rel->>PG: Poll unpublished execution_events
  Rel->>Red: PUBLISH ws:run:{run_id}
  Red-->>API: Fan-out to WebSocket subscribers
  API-->>U: Live DAG & log updates
```

## 5. Authentication Sequence Diagram

```mermaid
sequenceDiagram
  autonumber
  participant B as Browser (React)
  participant API as FastAPI Auth
  participant PG as PostgreSQL
  participant Red as Redis

  B->>API: POST /api/v1/auth/login (rate-limited via Redis)
  API->>PG: Verify user & bcrypt/argon2 password hash
  API->>PG: Insert refresh_sessions row (token_hash, family_id)
  API-->>B: 200 OK (in-memory access_token + HttpOnly refresh cookie)
  B->>API: GET /api/v1/workspaces/{id}/workflows (Bearer access_token)
  API-->>B: 200 OK
  Note over B,API: When access_token expires (401)
  B->>API: POST /api/v1/auth/refresh (HttpOnly cookie)
  API->>PG: Rotate refresh_sessions (revoke old, issue new)
  API-->>B: 200 OK (new access_token + rotated cookie)
  B->>API: POST /api/v1/ws/ticket (Bearer access_token)
  API->>Red: SETEX ws_ticket:{id} 30s user+run_scope
  API-->>B: 200 OK (one-time ticket)
```

## 6. Scheduler Lifecycle Diagram

```mermaid
flowchart TD
  Tick["Scheduler Poll Loop"] --> Due["Find enabled Cron Schedules (next_run_at <= now)"]
  Due --> Misfire{"Misfire Policy"}
  Misfire -->|SKIP| Advance["Advance next_run_at"]
  Misfire -->|FIRE_ONCE / CATCH_UP| Dedup["Unique (schedule_id, scheduled_for) Insert WorkflowRun"]
  Dedup --> Enqueue["Create TaskRuns + OutboxMessages"]
  Tick --> Leases["Scan Expired TaskAttempt Leases (lease_expires_at < now)"]
  Leases --> RetryCheck{"attempt < max_retries?"}
  RetryCheck -->|Yes| Backoff["Schedule Retry (exponential backoff + jitter) -> Outbox"]
  RetryCheck -->|No| FailTask["Mark TaskRun & WorkflowRun FAILED + Notification"]
```

## 7. Task State Machine

```mermaid
stateDiagram-v2
  [*] --> PENDING
  PENDING --> QUEUED : Outbox Dispatched
  QUEUED --> RUNNING : Worker Acquired Lease + Fence Token
  RUNNING --> SUCCEEDED : Fenced Result Committed
  RUNNING --> RETRY_WAIT : Transient Error / Lease Expired (attempts < max)
  RETRY_WAIT --> QUEUED : Backoff Elapsed
  RUNNING --> FAILED : Max Retries Exhausted / Fatal Error
  PENDING --> SKIPPED : Upstream Failed / Cancelled
  RUNNING --> CANCELLED : User Cancel
```

## 8. Worker Crash Recovery Diagram

```mermaid
sequenceDiagram
  participant W1 as Worker-1 (Crashes)
  participant PG as PostgreSQL
  participant Sch as Scheduler Lease Sweeper
  participant RMQ as RabbitMQ
  participant W2 as Worker-2 (Healthy)

  W1->>PG: Start Attempt #1 (fence=F1, lease=T+30s)
  Note over W1: Worker-1 killed (SIGKILL / pod deleted)
  Sch->>PG: Detect Attempt #1 lease_expires_at < now
  Sch->>PG: Mark Attempt #1 TIMED_OUT + schedule Attempt #2 + Outbox
  RMQ->>W2: Deliver Attempt #2
  W2->>PG: Start Attempt #2 (fence=F2, lease=T+60s)
  W2->>PG: Commit SUCCEEDED WHERE fence_token = F2
  Note over W1,PG: Any stale write from W1 with F1 affects 0 rows (fenced)
```

## 9. Real-Time Event Delivery Diagram

```mermaid
flowchart LR
  Mut["API / Scheduler / Worker"] -->|Same DB Tx| Ev[("execution_events (seq_id)")]
  Relay["Event Relay"] -->|Poll > stream_cursor| Ev
  Relay -->|PUBLISH| PubSub["Redis Pub/Sub"]
  PubSub --> API["FastAPI WS Manager"]
  API -->|last_seq < current| Replay["DB Replay from execution_events"]
  API -->|Bounded Queue| Client["Browser WebSocket Client"]
```

## 10. Kubernetes Deployment Diagram

```mermaid
flowchart TB
  User["Client / Port-Forward / Ingress"] --> Nginx["taskflowx-frontend (Nginx + CoreDNS 10.96.0.10)"]
  Nginx -->|/api/v1 & /ws| API["taskflowx-api Deployment"]
  subgraph K8s["Namespace: taskflowx"]
    API
    Sched["taskflowx-scheduler Deployment"]
    Disp["taskflowx-dispatcher Deployment"]
    Relay["taskflowx-event-relay Deployment"]
    Work["taskflowx-worker Deployment (1..3+ replicas)"]
    Mig["taskflowx-migrate Job (alembic upgrade head)"]
    PG[("postgres-0 StatefulSet + 2Gi PVC")]
    RMQ[("rabbitmq-0 StatefulSet + 1Gi PVC")]
    Red[("redis-0 StatefulSet + 1Gi PVC")]
  end
  API --> PG
  API --> Red
  Sched --> PG
  Disp --> PG
  Disp --> RMQ
  Work --> RMQ
  Work --> PG
  Relay --> PG
  Relay --> Red
```

## 11. CI/CD Pipeline Diagram

```mermaid
flowchart LR
  Push["Git Push / PR"] --> Lint["ci.yml: Ruff, mypy, Prettier, ESLint, Vitest, Pytest"]
  Lint --> Sec["ci.yml: Bandit, pip-audit, npm audit, Gitleaks"]
  Sec --> Build["docker-build.yml: Multi-stage API & Frontend Images + Trivy"]
  Build --> Helm["deploy.yml: Helm Lint + Dry-Run + K8s Rollout (Manual/Tag)"]
```

## 12. Architectural Trade-Offs & Limitations

- **PostgreSQL Polling vs CDC (Debezium)**: Outbox and Event Relay poll PostgreSQL on short intervals (`~0.5s–1s`). This avoids Kafka/Debezium operational complexity at small-to-medium scale, trading sub-10ms latency for simplicity and transactional durability.
- **At-Least-Once Delivery**: RabbitMQ + Outbox guarantees at-least-once task dispatch; fencing tokens prevent stale DB commits, while external side effects in user tasks must be idempotent.
- **Local Cluster Limits**: Docker Desktop Kubernetes verified pods, migration, E2E, worker recovery, and backups; `metrics-server`, KEDA, and Prometheus Operator CRDs are not installed locally, so HPA/KEDA runtime autoscaling remains unverified.
