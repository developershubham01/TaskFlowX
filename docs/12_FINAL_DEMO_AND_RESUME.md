# 12 — Final demonstration and resume

## Demo script
1. Start Compose and run migrations according to the actual README. Scale worker service to three replicas. Seed a local demo workspace and test user safely.
2. Open the dashboard and publish the example fork/join DAG. Trigger it and inspect task/worker IDs, parallel branch overlap and join dependency ordering.
3. Trigger a configured transient failure; show bounded retry/backoff and eventual success. Kill a demo worker during a slow registered task; show lease recovery and stale result protection. Demonstrate DLQ inspection without blindly replaying messages.
4. Disconnect/reconnect WebSocket; verify replay. Schedule a workflow and inspect the persisted occurrence. Show metrics, logs and test report.
5. Record measured benchmark results and environment; document remaining limitations.

## Final deliverables
Working repository, README setup and troubleshooting, Mermaid architecture/sequence diagrams, project tree, schema and API docs, sample workflow JSON, test and benchmark reports, Docker Compose, Kubernetes manifests, short demo recording/screenshots (user can create from running app). Mark each item DONE, PARTIAL or NOT RUN with evidence.

## Resume wording — use only after implementing the stated features
**TaskFlowX — Distributed Task Scheduling & Workflow Automation Engine**
Python, FastAPI, PostgreSQL, RabbitMQ, Redis, React, Docker, Kubernetes
- Engineered a distributed workflow execution engine with custom DAG scheduling, concurrent worker processes, priority queues and cron-based triggers.
- Implemented transactional outbox messaging, idempotent task processing, lease-based recovery, retry policies and role-based access control.
- Built real-time WebSocket monitoring and containerized services with automated unit, integration and resilience tests.

Mention Kubernetes deployment or measured throughput only if actually validated. Add repository and live demo links when available. Do not present the prompt pack itself as completed software.

## Interview topics
Why RabbitMQ rather than Redis for durable work? Why at-least-once delivery? What happens after commit before ACK? How do fencing and idempotency differ? How do two schedulers avoid double-run creation? What makes DAG validation O(V+E)? How do WebSocket reconnect and sequence replay work? What happens on Redis outage? What are priority fairness and timeout trade-offs?

## Prompt
Audit the finished repository against all phase specs. Run available checks, produce final implementation status, README, demo and truthful resume bullets based only on verified features. Report blockers and untested claims explicitly.
