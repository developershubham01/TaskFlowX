"""API process factory; starts even during dependency outages so liveness stays meaningful."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import JSONResponse, Response

from app.api import (
    auth_router,
    monitoring_router,
    runs_router,
    schedules_router,
    workflows_router,
    workspaces_router,
    ws_router,
)
from app.api.ws import WsConnectionManager, WsTicketStore
from app.core.config import Settings, get_settings
from app.core.health import DEPENDENCIES, Probe, dependency_probes, readiness
from app.core.logging import configure_logging
from app.core.metrics import ApiMetrics
from app.core.rate_limit import (
    InMemoryRateLimiterBackend,
    RateLimiter,
    RateLimitExceededError,
    RedisRateLimiterBackend,
)
from app.db.session import DatabaseManager
from app.services.exceptions import (
    AuthenticationError,
    AuthorizationError,
    ConflictError,
    NotFoundError,
    ValidationDomainError,
)

logger = logging.getLogger("taskflowx.api")


def create_app(
    settings: Settings | None = None,
    probes: dict[str, Probe] | None = None,
    rate_limiter: RateLimiter | None = None,
) -> FastAPI:
    config = settings or get_settings()
    if probes is not None and set(probes) != DEPENDENCIES:
        raise ValueError("All three dependency probes must be provided")

    api_metrics = ApiMetrics()

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        configure_logging(config.log_level)
        logger.info("service_started")
        db_manager = DatabaseManager(config)
        redis_client: Redis | None = None
        application.state.settings = config
        application.state.db_manager = db_manager
        application.state.metrics = api_metrics
        application.state.ws_manager = WsConnectionManager(
            max_connections=config.ws_max_connections,
            queue_maxsize=config.ws_queue_maxsize,
            metrics=api_metrics,
        )

        if rate_limiter is not None:
            application.state.rate_limiter = rate_limiter
        elif probes is not None:
            application.state.rate_limiter = RateLimiter(
                InMemoryRateLimiterBackend(),
                max_attempts=config.auth_rate_limit_attempts,
                window_seconds=config.auth_rate_limit_window_seconds,
            )
        else:
            redis_client = Redis.from_url(
                config.redis_url.get_secret_value(),
                socket_connect_timeout=config.health_timeout_seconds,
                socket_timeout=config.health_timeout_seconds,
                max_connections=max(64, config.ws_max_connections + 32),
            )
            application.state.rate_limiter = RateLimiter(
                RedisRateLimiterBackend(redis_client),
                max_attempts=config.auth_rate_limit_attempts,
                window_seconds=config.auth_rate_limit_window_seconds,
            )

        application.state.redis_client = redis_client
        application.state.ws_tickets = WsTicketStore(
            redis_client, ttl_seconds=config.ws_ticket_ttl_seconds
        )

        try:
            if probes is not None:
                application.state.probes = probes
                yield
            else:
                async with dependency_probes(config) as live_probes:
                    application.state.probes = live_probes
                    yield
        finally:
            if redis_client is not None:
                await redis_client.aclose()
            await db_manager.dispose()
            logger.info("service_stopped")

    application = FastAPI(
        title="TaskFlowX",
        version="0.3.0",
        description="Distributed task scheduling, execution, and real-time monitoring API",
        lifespan=lifespan,
        docs_url="/docs" if config.environment != "production" else None,
        redoc_url="/redoc" if config.environment != "production" else None,
        openapi_url="/openapi.json" if config.environment != "production" else None,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=config.cors_origins,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-CSRF-Token"],
        expose_headers=["X-Request-ID"],
        allow_credentials=True,
    )

    @application.middleware("http")
    async def request_context(request: Request, call_next: RequestResponseEndpoint) -> Response:
        content_length = request.headers.get("content-length")
        if content_length is not None:
            try:
                if int(content_length) > config.max_request_body_bytes:
                    return JSONResponse(
                        status_code=413,
                        content={"detail": "Request body exceeds maximum allowed size"},
                    )
            except ValueError:
                return JSONResponse(status_code=400, content={"detail": "Invalid Content-Length"})
        request_id = str(uuid4())  # Never trust user-supplied IDs in logs.
        started = perf_counter()
        api_metrics.http_active_requests.inc()
        try:
            response = await call_next(request)
        except Exception:
            logger.error("request_failed", extra={"request_id": request_id})
            response = JSONResponse({"detail": "Internal server error"}, status_code=500)
        finally:
            api_metrics.http_active_requests.dec()

        duration_s = perf_counter() - started
        api_metrics.http_requests_total.labels(
            method=request.method, status_code=str(response.status_code)
        ).inc()
        api_metrics.http_request_duration_seconds.labels(method=request.method).observe(duration_s)

        response.headers["X-Request-ID"] = request_id
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        logger.info(
            "request_completed",
            extra={
                "request_id": request_id,
                "status_code": response.status_code,
                "duration_ms": round(duration_s * 1000, 2),
            },
        )
        return response

    @application.exception_handler(AuthenticationError)
    async def handle_auth_error(_: Request, exc: AuthenticationError) -> JSONResponse:
        api_metrics.auth_failures_total.labels(reason="http_401").inc()
        return JSONResponse(
            {"detail": str(exc)},
            status_code=401,
            headers={"WWW-Authenticate": "Bearer"},
        )

    @application.exception_handler(AuthorizationError)
    async def handle_authz_error(_: Request, exc: AuthorizationError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=403)

    @application.exception_handler(NotFoundError)
    async def handle_not_found(_: Request, exc: NotFoundError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=404)

    @application.exception_handler(ConflictError)
    async def handle_conflict(_: Request, exc: ConflictError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=409)

    @application.exception_handler(ValidationDomainError)
    async def handle_validation(_: Request, exc: ValidationDomainError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=422)

    @application.exception_handler(RateLimitExceededError)
    async def handle_rate_limit(_: Request, exc: RateLimitExceededError) -> JSONResponse:
        api_metrics.rate_limit_events_total.inc()
        return JSONResponse(
            {"detail": str(exc)},
            status_code=429,
            headers={"Retry-After": str(exc.retry_after_seconds)},
        )

    @application.get("/health/live", tags=["health"])
    async def live() -> dict[str, str]:
        return {"status": "alive"}

    @application.get("/health/ready", tags=["health"])
    async def ready(request: Request) -> JSONResponse:
        report = await readiness(request.app.state.probes, config.health_timeout_seconds)
        return JSONResponse(report, status_code=503 if report["status"] == "not_ready" else 200)

    @application.get("/metrics", tags=["monitoring"], include_in_schema=False)
    async def metrics() -> Response:
        return Response(
            content=api_metrics.render(),
            media_type="text/plain; version=0.0.4; charset=utf-8",
        )

    application.include_router(auth_router)
    application.include_router(workspaces_router)
    application.include_router(workflows_router)
    application.include_router(runs_router)
    application.include_router(schedules_router)
    application.include_router(monitoring_router)
    application.include_router(ws_router)

    return application
