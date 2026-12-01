"""Bounded protocol-level checks; Redis loss degrades notifications, not durable execution."""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Literal, TypedDict, cast

import aio_pika
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import Settings

Probe = Callable[[], Awaitable[None]]
DEPENDENCIES = frozenset({"postgresql", "rabbitmq", "redis"})


class HealthReport(TypedDict):
    status: Literal["ready", "degraded", "not_ready"]
    dependencies: dict[str, str]


async def readiness(probes: dict[str, Probe], deadline_seconds: float) -> HealthReport:
    async def check(name: str, probe: Probe) -> tuple[str, str]:
        try:
            async with asyncio.timeout(deadline_seconds):
                await probe()
            return name, "up"
        except Exception:
            # Error details can contain credentials or topology; do not expose them.
            return name, "down"

    results = dict(await asyncio.gather(*(check(name, probe) for name, probe in probes.items())))
    status: Literal["ready", "degraded", "not_ready"] = "ready"
    if results["postgresql"] != "up" or results["rabbitmq"] != "up":
        status = "not_ready"
    elif results["redis"] != "up":
        status = "degraded"
    return {"status": status, "dependencies": results}


@asynccontextmanager
async def dependency_probes(settings: Settings) -> AsyncIterator[dict[str, Probe]]:
    engine = create_async_engine(
        settings.database_url.get_secret_value(),
        pool_size=2,
        max_overflow=0,
        pool_timeout=settings.health_timeout_seconds,
        pool_pre_ping=True,
    )
    redis = Redis.from_url(
        settings.redis_url.get_secret_value(),
        socket_connect_timeout=settings.health_timeout_seconds,
        socket_timeout=settings.health_timeout_seconds,
        max_connections=4,
    )

    async def postgres_probe() -> None:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

    async def rabbitmq_probe() -> None:
        # No reconnect loop or topology mutation in a health request.
        connection = await aio_pika.connect(
            settings.rabbitmq_url.get_secret_value(), timeout=settings.health_timeout_seconds
        )
        async with connection:
            await connection.channel()

    async def redis_probe() -> None:
        await cast(Awaitable[bool], redis.ping())

    try:
        yield {"postgresql": postgres_probe, "rabbitmq": rabbitmq_probe, "redis": redis_probe}
    finally:
        await redis.aclose()
        await engine.dispose()
