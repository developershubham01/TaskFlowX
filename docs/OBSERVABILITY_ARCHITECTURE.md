# TaskFlowX Observability Architecture

TaskFlowX combines **metrics** (Prometheus + Alertmanager + Grafana), **real-time event streaming** (PostgreSQL `execution_events` + `event-relay` + Redis Pub/Sub + WebSockets), and **structured logging** (JSON logs + optional Loki/Alloy) behind an Nginx reverse proxy.

## End-to-End Topology

```mermaid
flowchart TB
    CLIENT["Browser / CLI"] -->|"HTTP & WS (:5173)\nDynamic DNS resolver 127.0.0.11"| NGINX["Nginx Frontend Proxy"]
    NGINX -->|"proxy_pass http://api:8000"| API["FastAPI API (:8000)"]

    subgraph Core Services
        API
        SCHED["Scheduler (:8001)"]
        DISP["Dispatcher (:8002)"]
        WRK["Workers x3 (:8003)"]
        RELAY["Event Relay (:8004)"]
    end

    subgraph Data & Messaging
        PG[("PostgreSQL (:5432)")]
        RMQ[("RabbitMQ (:5672 / :15692)")]
        REDIS[("Redis (:6379)")]
    end

    subgraph Observability
        PROM["Prometheus (:9090)"]
        AM["Alertmanager (:9093)"]
        GRAF["Grafana (:3000)"]
        PGEXP["postgres-exporter (:9187)"]
        RDEXP["redis-exporter (:9121)"]
    end

    API & SCHED & DISP & WRK & RELAY --> PG
    DISP & WRK --> RMQ
    RELAY -->|"PUBLISH"| REDIS
    REDIS -->|"SUBSCRIBE"| API

    PROM -->|"Scrape /metrics"| API & SCHED & DISP & WRK & RELAY & RMQ & PGEXP & RDEXP
    PROM -->|"Evaluate 14 rules"| AM
    GRAF -->|"Query"| PROM
```

## Key Design Decisions

1. **Dynamic Upstream DNS in Nginx (`frontend/nginx.conf`)**:
   Uses `resolver 127.0.0.11 valid=10s ipv6=off;` and `set $api_upstream http://api:8000;` so Nginx never caches a stale container IP when `api` is recreated or restarted.
2. **PostgreSQL as Source of Truth**:
   Redis Pub/Sub never holds the only copy of an event. Every WebSocket reconnect replays missed sequences from `execution_events`.
3. **Zero Privileged Socket Mounts**:
   Neither Grafana Alloy nor any application container mounts the host Docker socket.
