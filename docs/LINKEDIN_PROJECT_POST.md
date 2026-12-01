# LinkedIn Project Announcement — TaskFlowX

I'm excited to share **TaskFlowX**, a personal engineering project I built to explore distributed workflow orchestration, fault-tolerant task execution, and real-time observability.

### Why I Built It
Running multi-step jobs inside API handlers breaks down as soon as tasks run long, fail transiently, or a worker crashes mid-execution. I wanted to build an end-to-end DAG orchestration engine from first principles to understand how systems like Airflow and Temporal handle state, messaging, and failure recovery.

### What TaskFlowX Does
- **Visual DAG Builder & Validation**: Built a React Flow + TypeScript canvas with Dagre auto-layout and an $O(V+E)$ Kahn's algorithm validator on the FastAPI backend to prevent cycles.
- **Durable Execution & Outbox Pattern**: PostgreSQL 17 acts as the single source of truth. An Outbox Dispatcher uses `FOR UPDATE SKIP LOCKED` to publish tasks reliably to RabbitMQ priority queues.
- **Crash Recovery with Leases & Fencing**: Distributed Python workers renew time-bounded leases and commit results using UUID fencing tokens. When I killed a worker pod mid-run in Kubernetes, the scheduler detected the expired lease and re-dispatched the task to a healthy worker, finishing the workflow in 3.85s.
- **Real-Time WebSockets**: Workers and the scheduler emit durable `execution_events` to PostgreSQL, which an Event Relay fans out via Redis Pub/Sub to ticket-authenticated WebSockets with sequence-based replay.
- **Kubernetes & Observability**: Packaged with a Helm chart, Prometheus, Grafana, Alertmanager, Loki, and automated PostgreSQL backup/restore scripts.

### Key Debugging Lessons
- **WebSocket Concurrency**: Load testing 50 concurrent WebSocket clients initially dropped 27 connections (`1008`) because the shared Redis client pool was capped at 16 connections. Sizing the pool dynamically brought WebSocket load tests to **50/50**.
- **Kubernetes Networking & Hooks**: Solved Nginx startup DNS failures in K8s using CoreDNS `10.96.0.10` dynamic upstream resolution, and avoided Helm pre-install deadlocks by ordering the Alembic migration job after StatefulSet startup.
- **Honest Security Gates**: Trivy scanning cut frontend container CVEs from 101 to 10, while 4 upstream `nginx 1.30.6-r1` CVEs keep public production deployment blocked until the upstream base image ships `1.30.7-r0`.

Repository: `https://github.com/developershubham01/TaskFlowX`

#Python #FastAPI #PostgreSQL #RabbitMQ #Redis #React #TypeScript #Kubernetes #Docker #DistributedSystems #SoftwareEngineering
