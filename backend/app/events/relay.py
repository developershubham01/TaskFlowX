"""Independent Redis Event Relay service for durable execution lifecycle events (Phase 08)."""

from __future__ import annotations

import asyncio
import json
import logging
import signal
import socket
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from time import perf_counter
from typing import cast

from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram, generate_latest
from redis.asyncio import Redis
from sqlalchemy import or_, select, update

from app.core.config import Settings, get_settings
from app.core.event_loop import create_event_loop
from app.core.logging import configure_logging
from app.db.base import utc_now
from app.db.models import ExecutionEvent, OutboxStatus
from app.db.session import DatabaseManager
from app.events.schemas import LifecycleEventMessage

logger = logging.getLogger("taskflowx.relay")


class RelayPrometheusMetrics:
    """Prometheus metrics for the Event Relay service."""

    def __init__(self, instance_id: str) -> None:
        self.instance_id = instance_id
        self.registry = CollectorRegistry()
        self.published_total = Counter(
            "taskflowx_relay_published_events_total",
            "Total lifecycle events published to Redis",
            registry=self.registry,
        )
        self.redis_failures_total = Counter(
            "taskflowx_relay_redis_failures_total",
            "Total Redis publication failures",
            registry=self.registry,
        )
        self.pending_events = Gauge(
            "taskflowx_relay_pending_events",
            "Current pending lifecycle events in PostgreSQL",
            registry=self.registry,
        )
        self.delivery_latency_seconds = Histogram(
            "taskflowx_relay_delivery_latency_seconds",
            "Delay between event creation and Redis publication",
            registry=self.registry,
        )

    def render(self) -> bytes:
        return generate_latest(self.registry)


@dataclass
class RelayTickResult:
    claimed: int = 0
    published: int = 0
    failed: int = 0


def channels_for_event(prefix: str, ev: LifecycleEventMessage) -> list[str]:
    """Compute Redis Pub/Sub channels for a lifecycle event."""
    channels: list[str] = []
    if ev.workspace_id is not None:
        channels.append(f"{prefix}:workspace:{ev.workspace_id}")
    if ev.workflow_run_id is not None:
        channels.append(f"{prefix}:run:{ev.workflow_run_id}")
    if ev.event_type.startswith("worker.") or ev.event_type.startswith("dispatcher."):
        channels.append(f"{prefix}:workers")
    if not channels:
        channels.append(f"{prefix}:global")
    return channels


class EventRelayService:
    """Claims durable ExecutionEvent rows in short TXs and broadcasts hints via Redis Pub/Sub."""

    def __init__(
        self,
        settings: Settings,
        *,
        instance_id: str | None = None,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self.settings = settings
        self.instance_id = (
            instance_id
            or settings.event_relay_instance_id
            or f"relay-{socket.gethostname()}-{uuid.uuid4().hex[:6]}"
        )
        self.clock = clock
        self.metrics = RelayPrometheusMetrics(self.instance_id)

    async def run_tick(self, db: DatabaseManager, redis: Redis | None) -> RelayTickResult:
        result = RelayTickResult()
        now_utc = self.clock()
        claim_expiry = now_utc + timedelta(seconds=self.settings.event_relay_claim_ttl_seconds)

        # 1. Short DB TX: claim PENDING or expired-claim CLAIMED events
        claimed: list[tuple[ExecutionEvent, LifecycleEventMessage]] = []
        async with db.transaction() as session:
            stmt = (
                select(ExecutionEvent)
                .where(
                    or_(
                        (ExecutionEvent.relay_status == OutboxStatus.PENDING)
                        & (ExecutionEvent.available_at <= now_utc),
                        (ExecutionEvent.relay_status == OutboxStatus.CLAIMED)
                        & (ExecutionEvent.claim_expires_at.is_not(None))
                        & (ExecutionEvent.claim_expires_at <= now_utc),
                    )
                )
                .order_by(ExecutionEvent.created_at.asc(), ExecutionEvent.sequence.asc())
                .limit(self.settings.event_relay_batch_size)
                .with_for_update(skip_locked=True)
            )
            rows = list((await session.execute(stmt)).scalars().all())
            for row in rows:
                row.relay_status = OutboxStatus.CLAIMED
                row.claim_owner = self.instance_id
                row.claim_expires_at = claim_expiry
                row.attempts += 1
                msg = LifecycleEventMessage.model_validate(row)
                claimed.append((row, msg))

        if not claimed:
            return result
        result.claimed = len(claimed)

        # 2. Redis Pub/Sub I/O outside DB transaction
        published_ids: list[uuid.UUID] = []
        failed_rows: list[tuple[uuid.UUID, int, str]] = []
        for row, msg in claimed:
            if redis is None:
                failed_rows.append((row.id, row.attempts, "RedisUnavailable"))
                continue
            try:
                body = msg.model_dump_json()
                for channel in channels_for_event(self.settings.redis_channel_prefix, msg):
                    await redis.publish(channel, body)
                published_ids.append(row.id)
                latency = max(0.0, (self.clock() - msg.created_at).total_seconds())
                self.metrics.delivery_latency_seconds.observe(latency)
            except Exception as exc:
                failed_rows.append((row.id, row.attempts, type(exc).__name__))

        # 3. Short DB TX: update relay_status
        done_utc = self.clock()
        async with db.transaction() as session:
            if published_ids:
                await session.execute(
                    update(ExecutionEvent)
                    .where(
                        ExecutionEvent.id.in_(published_ids),
                        ExecutionEvent.claim_owner == self.instance_id,
                    )
                    .values(
                        relay_status=OutboxStatus.PUBLISHED,
                        published_at=done_utc,
                        claim_owner=None,
                        claim_expires_at=None,
                        last_error=None,
                    )
                )
                result.published = len(published_ids)
                self.metrics.published_total.inc(len(published_ids))
                logger.info("relay_published")

            for ev_id, attempts, err_name in failed_rows:
                backoff_s = min(30, 2 ** min(5, attempts))
                await session.execute(
                    update(ExecutionEvent)
                    .where(
                        ExecutionEvent.id == ev_id,
                        ExecutionEvent.claim_owner == self.instance_id,
                    )
                    .values(
                        relay_status=OutboxStatus.PENDING,
                        available_at=done_utc + timedelta(seconds=backoff_s),
                        claim_owner=None,
                        claim_expires_at=None,
                        last_error=err_name[:500],
                    )
                )
                result.failed += 1
                self.metrics.redis_failures_total.inc()
                logger.warning("relay_publish_failed")

        return result


async def _start_health_server(
    relay: EventRelayService, redis: Redis, host: str, port: int
) -> asyncio.Server:
    async def handle_client(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            raw_line = await asyncio.wait_for(reader.readline(), timeout=2.0)
            request_line = raw_line.decode("ascii", errors="ignore")
            path = request_line.split(" ")[1] if " " in request_line else "/health"
            if path == "/metrics":
                body = relay.metrics.render()
                content_type = "text/plain; version=0.0.4; charset=utf-8"
                status_line = "HTTP/1.1 200 OK"
            else:
                redis_ok = False
                try:
                    await asyncio.wait_for(cast(Awaitable[bool], redis.ping()), timeout=1.5)
                    redis_ok = True
                except Exception:
                    redis_ok = False
                status_line = "HTTP/1.1 200 OK"
                body = json.dumps(
                    {
                        "status": "alive" if redis_ok else "degraded",
                        "instance_id": relay.instance_id,
                        "redis": "up" if redis_ok else "down",
                    }
                ).encode("utf-8")
                content_type = "application/json"

            header = (
                f"{status_line}\r\n"
                f"Content-Type: {content_type}\r\n"
                f"Content-Length: {len(body)}\r\n"
                f"Connection: close\r\n\r\n"
            ).encode("ascii")
            writer.write(header + body)
            await writer.drain()
        except Exception:
            pass
        finally:
            writer.close()

    return await asyncio.start_server(handle_client, host=host, port=port)


async def run_relay(settings: Settings | None = None) -> None:
    config = settings or get_settings()
    configure_logging(config.log_level)

    db = DatabaseManager(config)
    redis = Redis.from_url(
        config.redis_url.get_secret_value(),
        socket_connect_timeout=config.health_timeout_seconds,
        socket_timeout=config.health_timeout_seconds,
        max_connections=8,
    )
    relay = EventRelayService(config)
    stop_event = asyncio.Event()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:
            signal.signal(sig, lambda *_: stop_event.set())

    server = await _start_health_server(
        relay, redis, host="0.0.0.0", port=config.event_relay_health_port
    )
    logger.info("relay_started")

    try:
        while not stop_event.is_set():
            started = perf_counter()
            try:
                await relay.run_tick(db, redis)
            except Exception:
                logger.exception("relay_publish_failed")
            elapsed = perf_counter() - started
            wait_for = max(0.05, config.event_relay_poll_interval_seconds - elapsed)
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=wait_for)
            except TimeoutError:
                continue
    finally:
        server.close()
        await server.wait_closed()
        await redis.aclose()
        await db.dispose()
        logger.info("relay_stopped")


def main() -> None:
    asyncio.run(run_relay(), loop_factory=create_event_loop)


if __name__ == "__main__":
    main()
