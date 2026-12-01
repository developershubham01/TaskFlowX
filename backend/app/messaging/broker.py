"""Async RabbitMQ broker client with robust reconnect, publisher confirms, and topology setup."""

from __future__ import annotations

import json
import logging
from typing import Any

import aio_pika
from aio_pika import DeliveryMode, ExchangeType, Message
from aio_pika.abc import (
    AbstractChannel,
    AbstractExchange,
    AbstractQueue,
    AbstractRobustConnection,
)

from app.core.config import Settings
from app.messaging.topology import (
    DLQ_ROUTING_KEY,
    WORK_QUEUES,
)

logger = logging.getLogger("taskflowx.broker")


class RabbitMQBroker:
    """Manages robust AMQP connection, publisher-confirmed channel, and durable topology."""

    def __init__(
        self, settings: Settings, *, prefetch_count: int = 8, prefix: str = "taskflowx"
    ) -> None:
        self._url = settings.rabbitmq_url.get_secret_value()
        self._timeout = settings.rabbitmq_connect_timeout_seconds
        self._prefetch_count = prefetch_count
        self._prefix = prefix
        self._tasks_exchange_name = f"{prefix}.tasks"
        self._dlx_exchange_name = f"{prefix}.dlx"
        self._dlq_queue_name = f"{prefix}.tasks.dead"
        self._connection: AbstractRobustConnection | None = None
        self._channel: AbstractChannel | None = None
        self._tasks_exchange: AbstractExchange | None = None
        self._dlx_exchange: AbstractExchange | None = None
        self._queues: dict[str, AbstractQueue] = {}

    @property
    def is_connected(self) -> bool:
        return (
            self._connection is not None
            and not self._connection.is_closed
            and self._channel is not None
            and not self._channel.is_closed
        )

    async def connect(self) -> None:
        """Connect with automatic reconnect and declare durable exchanges and queues."""
        if self.is_connected:
            return
        self._connection = await aio_pika.connect_robust(self._url, timeout=self._timeout)
        self._channel = await self._connection.channel(publisher_confirms=True)
        await self._channel.set_qos(prefetch_count=self._prefetch_count)

        self._dlx_exchange = await self._channel.declare_exchange(
            self._dlx_exchange_name, ExchangeType.DIRECT, durable=True
        )
        dlq = await self._channel.declare_queue(self._dlq_queue_name, durable=True)
        await dlq.bind(self._dlx_exchange, routing_key=DLQ_ROUTING_KEY)
        self._queues[self._dlq_queue_name] = dlq

        self._tasks_exchange = await self._channel.declare_exchange(
            self._tasks_exchange_name, ExchangeType.DIRECT, durable=True
        )
        for spec in WORK_QUEUES:
            q_name = f"{self._prefix}.{spec.name.removeprefix('taskflowx.')}"
            queue = await self._channel.declare_queue(
                q_name,
                durable=True,
                arguments={
                    "x-dead-letter-exchange": self._dlx_exchange_name,
                    "x-dead-letter-routing-key": DLQ_ROUTING_KEY,
                },
            )
            await queue.bind(self._tasks_exchange, routing_key=spec.routing_key)
            self._queues[q_name] = queue

    async def ensure_connected(self) -> None:
        if not self.is_connected:
            await self.connect()

    async def publish_task_event(
        self,
        *,
        routing_key: str,
        payload: dict[str, Any],
        message_id: str,
        mandatory: bool = True,
    ) -> None:
        """Publish a persistent JSON message with publisher confirms and mandatory routing."""
        await self.ensure_connected()
        assert self._tasks_exchange is not None
        message = Message(
            body=json.dumps(payload, separators=(",", ":")).encode("utf-8"),
            delivery_mode=DeliveryMode.PERSISTENT,
            content_type="application/json",
            message_id=message_id,
        )
        await self._tasks_exchange.publish(
            message, routing_key=routing_key, mandatory=mandatory, timeout=self._timeout
        )

    async def publish_dead_letter(
        self,
        *,
        body: bytes,
        message_id: str | None,
        headers: dict[str, Any],
    ) -> None:
        """Publish a malformed or permanently invalid message to the DLX/DLQ."""
        await self.ensure_connected()
        assert self._dlx_exchange is not None
        message = Message(
            body=body,
            delivery_mode=DeliveryMode.PERSISTENT,
            content_type="application/json",
            message_id=message_id,
            headers=headers,
        )
        await self._dlx_exchange.publish(
            message, routing_key=DLQ_ROUTING_KEY, mandatory=True, timeout=self._timeout
        )

    async def get_message(self, queue_name: str) -> aio_pika.abc.AbstractIncomingMessage | None:
        """Fetch a single message without auto-ack for weighted priority polling."""
        await self.ensure_connected()
        queue = self._queues[queue_name]
        return await queue.get(fail=False, no_ack=False, timeout=self._timeout)

    async def close(self) -> None:
        if self._channel is not None and not self._channel.is_closed:
            await self._channel.close()
        if self._connection is not None and not self._connection.is_closed:
            await self._connection.close()
        self._channel = None
        self._connection = None
        self._queues.clear()

    async def cleanup_test_topology(self) -> None:
        """Delete isolated test queues and exchanges (never used on production prefix)."""
        if self._prefix == "taskflowx" or self._channel is None:
            return
        for q in list(self._queues.values()):
            await q.delete(if_unused=False, if_empty=False)
        if self._tasks_exchange is not None:
            await self._tasks_exchange.delete(if_unused=False)
        if self._dlx_exchange is not None:
            await self._dlx_exchange.delete(if_unused=False)
