"""API process factory; starts even during dependency outages so liveness stays meaningful."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import JSONResponse, Response

from app.core.config import Settings, get_settings
from app.core.health import DEPENDENCIES, Probe, dependency_probes, readiness
from app.core.logging import configure_logging

logger = logging.getLogger("taskflowx.api")


def create_app(settings: Settings | None = None, probes: dict[str, Probe] | None = None) -> FastAPI:
    config = settings or get_settings()
    if probes is not None and set(probes) != DEPENDENCIES:
        raise ValueError("All three dependency probes must be provided")

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        configure_logging(config.log_level)
        logger.info("service_started")
        try:
            if probes is not None:
                application.state.probes = probes
                yield
            else:
                async with dependency_probes(config) as live_probes:
                    application.state.probes = live_probes
                    yield
        finally:
            logger.info("service_stopped")

    application = FastAPI(
        title="TaskFlowX",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/docs" if config.environment != "production" else None,
        redoc_url=None,
        openapi_url="/openapi.json" if config.environment != "production" else None,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=config.cors_origins,
        allow_methods=["GET"],
        allow_headers=["Content-Type"],
        expose_headers=["X-Request-ID"],
        allow_credentials=False,
    )

    @application.middleware("http")
    async def request_context(request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = str(uuid4())  # Never trust user-supplied IDs in logs.
        started = perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            logger.error("request_failed", extra={"request_id": request_id})
            response = JSONResponse({"detail": "Internal server error"}, status_code=500)
        response.headers["X-Request-ID"] = request_id
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        logger.info(
            "request_completed",
            extra={
                "request_id": request_id,
                "status_code": response.status_code,
                "duration_ms": round((perf_counter() - started) * 1000, 2),
            },
        )
        return response

    @application.get("/health/live", tags=["health"])
    async def live() -> dict[str, str]:
        return {"status": "alive"}

    @application.get("/health/ready", tags=["health"])
    async def ready(request: Request) -> JSONResponse:
        report = await readiness(request.app.state.probes, config.health_timeout_seconds)
        return JSONResponse(report, status_code=503 if report["status"] == "not_ready" else 200)

    return application
