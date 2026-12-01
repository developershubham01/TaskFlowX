# TaskFlowX — Future Roadmap

1. **Container Security**: Rebuild `taskflowx-frontend` as soon as `nginxinc/nginx-unprivileged:stable-alpine` ships `nginx 1.30.7-r0+` (or migrate static serving to Caddy/Distroless) to clear the 4 CRITICAL CVEs.
2. **Autoscaling Verification**: Install `metrics-server` and KEDA in a staging Kubernetes cluster to validate RabbitMQ queue-depth-driven worker autoscaling (`0 -> N`).
3. **Event-Driven Outbox & Relay**: Replace short-interval PostgreSQL polling with `LISTEN/NOTIFY` wakeups or Debezium CDC for sub-50ms task dispatch latency at higher scale.
4. **Test Coverage**: Add unit/integration tests for entrypoint loops (`__main__.py`, `scheduler/main.py`, `worker/main.py`) and React page components to exceed 85% backend / 80% frontend coverage.
5. **Distributed Tracing**: Add OpenTelemetry instrumentation across FastAPI, RabbitMQ AMQP headers, and Python workers.
