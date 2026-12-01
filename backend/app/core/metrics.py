"""Low-cardinality Prometheus metrics using prometheus_client."""

from __future__ import annotations

from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram, generate_latest


class ApiMetrics:
    """Prometheus metrics for the FastAPI API & WebSocket server."""

    def __init__(self) -> None:
        self.registry = CollectorRegistry()
        self.http_requests_total = Counter(
            "taskflowx_api_http_requests_total",
            "Total HTTP requests",
            ["method", "status_code"],
            registry=self.registry,
        )
        self.http_request_duration_seconds = Histogram(
            "taskflowx_api_http_request_duration_seconds",
            "HTTP request latency in seconds",
            ["method"],
            registry=self.registry,
        )
        self.http_active_requests = Gauge(
            "taskflowx_api_http_active_requests",
            "In-flight HTTP requests",
            registry=self.registry,
        )
        self.auth_failures_total = Counter(
            "taskflowx_api_auth_failures_total",
            "Total authentication failures",
            ["reason"],
            registry=self.registry,
        )
        self.rate_limit_events_total = Counter(
            "taskflowx_api_rate_limit_events_total",
            "Total rate-limit rejections",
            registry=self.registry,
        )
        self.ws_active_connections = Gauge(
            "taskflowx_ws_active_connections",
            "Currently open WebSocket connections",
            ["scope"],
            registry=self.registry,
        )
        self.ws_disconnections_total = Counter(
            "taskflowx_ws_disconnections_total",
            "Total WebSocket disconnections",
            ["reason"],
            registry=self.registry,
        )
        self.ws_replay_requests_total = Counter(
            "taskflowx_ws_replay_requests_total",
            "Total event replay requests",
            registry=self.registry,
        )

    def render(self) -> bytes:
        return generate_latest(self.registry)
