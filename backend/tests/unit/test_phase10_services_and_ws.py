"""Unit tests for WebSocket ticket/connection management and production security guards."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

import pytest

from app.api.ws import WsConnectionManager, WsTicketStore
from app.core.config import Settings
from app.core.metrics import ApiMetrics


async def test_ws_ticket_store_single_use_and_expiry() -> None:
    store = WsTicketStore(redis=None, ttl_seconds=30)
    ticket = await store.mint({"user_id": "u1", "scope": "workspace", "resource_id": "ws1"})
    first = await store.consume(ticket)
    assert first is not None
    assert first["user_id"] == "u1"

    # Single-use: second consume must return None
    assert await store.consume(ticket) is None

    # Expired ticket returns None
    expired = await store.mint({"user_id": "u2"})
    data, _ = store._mem[expired]
    store._mem[expired] = (data, datetime.now(UTC) - timedelta(seconds=1))
    assert await store.consume(expired) is None


async def test_ws_connection_manager_capacity_and_slow_client() -> None:
    metrics = ApiMetrics()
    mgr = WsConnectionManager(max_connections=1, queue_maxsize=1, metrics=metrics)
    ws1 = MagicMock()
    ws2 = MagicMock()

    assert mgr.can_accept() is True
    q1 = mgr.register(ws1, "workspace")
    assert mgr.can_accept() is False
    assert mgr.enqueue_nonblocking(ws1, "msg-1") is True
    # Queue maxsize=1: second enqueue returns False (slow client)
    assert mgr.enqueue_nonblocking(ws1, "msg-2") is False
    assert q1.get_nowait() == "msg-1"

    assert mgr.enqueue_nonblocking(ws2, "msg-x") is False
    mgr.unregister(ws1, reason="closed")
    assert mgr.can_accept() is True


def test_production_settings_reject_dev_jwt_and_insecure_cookies() -> None:
    with pytest.raises(ValueError, match="TASKFLOWX_JWT_SECRET_KEY"):
        Settings(environment="production", cookie_secure=True)

    with pytest.raises(ValueError, match="TASKFLOWX_COOKIE_SECURE"):
        Settings(
            environment="production",
            jwt_secret_key="a-very-strong-production-secret-at-least-32-chars",  # type: ignore[arg-type]
            cookie_secure=False,
        )
