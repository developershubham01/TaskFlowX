"""Transactional Outbox Dispatcher service and entrypoint (Phase 07)."""

from __future__ import annotations

import asyncio
import json
import logging
import signal
import socket
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import or_, select, update

from app.core.config import Settings, get_settings
from app.core.event_loop import create_event_loop
from app.core.logging import configure_logging
from app.db.base import utc_now
from app.db.models import DeadLetterEvent, OutboxEvent, OutboxStatus, TaskPriority
from app.db.session import DatabaseManager
from app.messaging.broker import RabbitMQBroker
from app.messaging.topology import VALID_ROUTING_KEYS

logger = logging.getLogger("taskflowx.dispatcher")


class OutboxDispatchMessage(BaseModel):
    """Validated Phase 06 -> Phase 07 outbox message contract."""

    event_id: uuid.UUID
    event_type: Literal["task.dispatch"]
    schema_version: Literal["1.0"]
    workspace_id: uuid.UUID
    workflow_run_id: uuid.UUID
    task_run_id: uuid.UUID
    workflow_version_id: uuid.UUID
    node_key: str = Field(min_length=1, max_length=100)
    task_type: str = Field(min_length=1, max_length=100)
    config: dict[str, Any] = Field(default_factory=dict)
    priority: TaskPriority
    dispatch_attempt: int = Field(ge=1)
    created_at: str


@dataclass
class DispatcherMetrics:
    published_total: int = 0
    publish_failures_total: int = 0
    dead_lettered_total: int = 0
    claims_recovered_total: int = 0

    def to_dict(self) -> dict[str, int]:
        return {
            "published_total": self.published_total,
            "publish_failures_total": self.publish_failures_total,
            "dead_lettered_total": self.dead_lettered_total,
            "claims_recovered_total": self.claims_recovered_total,
        }

    def to_prometheus_text(self, instance_id: str) -> str:
        lbl = f'instance="{instance_id}"'
        return (
            "# HELP taskflowx_dispatcher_published_total Confirmed RabbitMQ publishes\n"
            "# TYPE taskflowx_dispatcher_published_total counter\n"
            f"taskflowx_dispatcher_published_total{{{lbl}}} {self.published_total}\n"
            "# HELP taskflowx_dispatcher_publish_failures_total Failed RabbitMQ publish attempts\n"
            "# TYPE taskflowx_dispatcher_publish_failures_total counter\n"
            f"taskflowx_dispatcher_publish_failures_total{{{lbl}}} {self.publish_failures_total}\n"
            "# HELP taskflowx_dispatcher_dead_lettered_total Invalid outbox events dead-lettered\n"
            "# TYPE taskflowx_dispatcher_dead_lettered_total counter\n"
            f"taskflowx_dispatcher_dead_lettered_total{{{lbl}}} {self.dead_lettered_total}\n"
        )


@dataclass
class DispatchTickResult:
    claimed: int = 0
    published: int = 0
    failed: int = 0
    dead_lettered: int = 0


class DispatcherService:
    """Claims outbox rows in short DB transactions and publishes to RabbitMQ outside TX."""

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
            or settings.dispatcher_instance_id
            or f"dispatcher-{socket.gethostname()}-{uuid.uuid4().hex[:6]}"
        )
        self.clock = clock
        self.metrics = DispatcherMetrics()

    async def run_tick(self, db: DatabaseManager, broker: RabbitMQBroker) -> DispatchTickResult:
        result = DispatchTickResult()
        now_utc = self.clock()
        claim_expiry = now_utc + timedelta(seconds=self.settings.dispatcher_claim_ttl_seconds)

        # 1. Short DB transaction: claim PENDING or expired-claim CLAIMED events
        claimed_rows: list[tuple[uuid.UUID, str, dict[str, Any], int, bool]] = []
        async with db.transaction() as session:
            stmt = (
                select(OutboxEvent)
                .where(
                    or_(
                        (OutboxEvent.status == OutboxStatus.PENDING)
                        & (OutboxEvent.available_at <= now_utc),
                        (OutboxEvent.status == OutboxStatus.CLAIMED)
                        & (OutboxEvent.claim_expires_at.is_not(None))
                        & (OutboxEvent.claim_expires_at <= now_utc),
                    )
                )
                .order_by(OutboxEvent.available_at.asc())
                .limit(self.settings.dispatcher_batch_size)
                .with_for_update(skip_locked=True)
            )
            events = list((await session.execute(stmt)).scalars().all())
            for ev in events:
                was_expired_claim = ev.status == OutboxStatus.CLAIMED
                ev.status = OutboxStatus.CLAIMED
                ev.claim_owner = self.instance_id
                ev.claim_expires_at = claim_expiry
                ev.attempts += 1
                claimed_rows.append(
                    (ev.id, ev.topic, dict(ev.payload), ev.attempts, was_expired_claim)
                )
                if was_expired_claim:
                    self.metrics.claims_recovered_total += 1

        if not claimed_rows:
            return result
        result.claimed = len(claimed_rows)

        # 2. Network I/O outside DB transaction: validate & publish with publisher confirms
        confirmed_ids: list[uuid.UUID] = []
        transient_failures: list[tuple[uuid.UUID, int, str]] = []
        permanent_failures: list[tuple[uuid.UUID, str, dict[str, Any], str]] = []

        for ev_id, topic, payload, attempts, _ in claimed_rows:
            try:
                if topic not in VALID_ROUTING_KEYS:
                    raise ValueError(f"Unsupported routing key: {topic}")
                validated = OutboxDispatchMessage.model_validate(payload)
            except (ValidationError, ValueError) as exc:
                reason = f"Invalid outbox payload: {type(exc).__name__}"
                permanent_failures.append((ev_id, topic, payload, reason))
                continue

            try:
                await broker.publish_task_event(
                    routing_key=topic,
                    payload=validated.model_dump(mode="json"),
                    message_id=str(validated.event_id),
                    mandatory=True,
                )
                confirmed_ids.append(ev_id)
            except Exception as exc:
                transient_failures.append((ev_id, attempts, type(exc).__name__))

        # 3. Short DB transaction: record confirmed publications, backoffs, or dead letters
        done_utc = self.clock()
        async with db.transaction() as session:
            if confirmed_ids:
                await session.execute(
                    update(OutboxEvent)
                    .where(
                        OutboxEvent.id.in_(confirmed_ids),
                        OutboxEvent.claim_owner == self.instance_id,
                    )
                    .values(
                        status=OutboxStatus.PUBLISHED,
                        published_at=done_utc,
                        claim_owner=None,
                        claim_expires_at=None,
                        last_error=None,
                    )
                )
                result.published = len(confirmed_ids)
                self.metrics.published_total += len(confirmed_ids)
                logger.info("dispatcher_published")

            for ev_id, attempts, err_name in transient_failures:
                backoff_s = min(60, 2 ** min(6, attempts))
                await session.execute(
                    update(OutboxEvent)
                    .where(
                        OutboxEvent.id == ev_id,
                        OutboxEvent.claim_owner == self.instance_id,
                    )
                    .values(
                        status=OutboxStatus.PENDING,
                        available_at=done_utc + timedelta(seconds=backoff_s),
                        claim_owner=None,
                        claim_expires_at=None,
                        last_error=err_name[:500],
                    )
                )
                result.failed += 1
                self.metrics.publish_failures_total += 1
                logger.warning("dispatcher_publish_failed")

            for ev_id, topic, payload, reason in permanent_failures:
                await session.execute(
                    update(OutboxEvent)
                    .where(OutboxEvent.id == ev_id)
                    .values(
                        status=OutboxStatus.FAILED,
                        claim_owner=None,
                        claim_expires_at=None,
                        last_error=reason[:500],
                    )
                )
                task_run_id = None
                try:
                    if "task_run_id" in payload:
                        task_run_id = uuid.UUID(str(payload["task_run_id"]))
                except (ValueError, TypeError):
                    task_run_id = None
                session.add(
                    DeadLetterEvent(
                        event_id=ev_id,
                        task_run_id=task_run_id,
                        original_routing_key=topic,
                        failure_reason=reason[:500],
                        delivery_info={"source": "dispatcher", "instance_id": self.instance_id},
                        failed_at=done_utc,
                    )
                )
                result.dead_lettered += 1
                self.metrics.dead_lettered_total += 1
                logger.warning("dispatcher_dead_lettered")

        # Best-effort DLQ publish for permanent failures
        for ev_id, topic, payload, reason in permanent_failures:
            try:
                await broker.publish_dead_letter(
                    body=json.dumps(payload, separators=(",", ":")).encode("utf-8"),
                    message_id=str(ev_id),
                    headers={"x-failure-reason": reason, "x-original-routing-key": topic},
                )
            except Exception:
                pass

        return result


async def _start_health_server(
    dispatcher: DispatcherService, broker: RabbitMQBroker, host: str, port: int
) -> asyncio.Server:
    async def handle_client(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            raw_line = await asyncio.wait_for(reader.readline(), timeout=2.0)
            request_line = raw_line.decode("ascii", errors="ignore")
            path = request_line.split(" ")[1] if " " in request_line else "/health"
            if path == "/metrics":
                body = dispatcher.metrics.to_prometheus_text(dispatcher.instance_id).encode("utf-8")
                content_type = "text/plain; version=0.0.4; charset=utf-8"
                status_line = "HTTP/1.1 200 OK"
            else:
                healthy = broker.is_connected
                status_line = "HTTP/1.1 200 OK" if healthy else "HTTP/1.1 503 Service Unavailable"
                body = json.dumps(
                    {
                        "status": "alive" if healthy else "degraded",
                        "instance_id": dispatcher.instance_id,
                        "metrics": dispatcher.metrics.to_dict(),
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


async def run_dispatcher(settings: Settings | None = None) -> None:
    config = settings or get_settings()
    configure_logging(config.log_level)

    db = DatabaseManager(config)
    broker = RabbitMQBroker(config)
    dispatcher = DispatcherService(config)
    stop_event = asyncio.Event()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:
            signal.signal(sig, lambda *_: stop_event.set())

    try:
        await broker.connect()
    except Exception:
        logger.warning("dispatcher_publish_failed")

    server = await _start_health_server(
        dispatcher, broker, host="0.0.0.0", port=config.dispatcher_health_port
    )
    logger.info("dispatcher_started")

    try:
        while not stop_event.is_set():
            try:
                await dispatcher.run_tick(db, broker)
            except Exception:
                logger.exception("dispatcher_publish_failed")
            try:
                await asyncio.wait_for(
                    stop_event.wait(), timeout=config.dispatcher_poll_interval_seconds
                )
            except TimeoutError:
                continue
    finally:
        server.close()
        await server.wait_closed()
        await broker.close()
        await db.dispose()
        logger.info("dispatcher_stopped")


def main() -> None:
    asyncio.run(run_dispatcher(), loop_factory=create_event_loop)


if __name__ == "__main__":
    main()
