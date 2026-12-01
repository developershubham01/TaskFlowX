"""Authenticated WebSocket server with single-use tickets, Redis Pub/Sub, and DB replay."""

from __future__ import annotations

import asyncio
import json
import logging
import secrets
import uuid
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request, WebSocket, WebSocketDisconnect, status
from pydantic import BaseModel
from redis.asyncio import Redis
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_app_settings, get_current_user, get_db_session
from app.core.config import Settings
from app.core.metrics import ApiMetrics
from app.core.rbac import Permission
from app.db.models import ExecutionEvent, Role, TaskExecutionLog, User, WorkspaceMembership
from app.db.session import DatabaseManager
from app.events.schemas import LifecycleEventMessage
from app.services.exceptions import AuthorizationError
from app.services.run_service import RunService
from app.services.workspace_service import WorkspaceService

logger = logging.getLogger("taskflowx.ws")

router = APIRouter(prefix="/api/v1", tags=["websocket"])

WsScope = Literal["workspace", "run", "run_logs", "workers"]


class WsTicketRequest(BaseModel):
    scope: WsScope
    resource_id: uuid.UUID | None = None


class WsTicketResponse(BaseModel):
    ticket: str
    expires_in: int


class WsTicketStore:
    """Short-lived, single-use WebSocket ticket store backed by Redis with memory fallback."""

    def __init__(self, redis: Redis | None, ttl_seconds: int = 30) -> None:
        self._redis = redis
        self._ttl = ttl_seconds
        self._mem: dict[str, tuple[dict[str, Any], datetime]] = {}

    async def mint(self, data: dict[str, Any]) -> str:
        ticket = secrets.token_urlsafe(32)
        payload = json.dumps(data, separators=(",", ":"))
        if self._redis is not None:
            try:
                await self._redis.setex(f"ws_ticket:{ticket}", self._ttl, payload)
                return ticket
            except Exception:
                pass
        self._mem[ticket] = (data, datetime.now(UTC) + timedelta(seconds=self._ttl))
        return ticket

    async def consume(self, ticket: str) -> dict[str, Any] | None:
        if self._redis is not None:
            try:
                raw = await self._redis.getdel(f"ws_ticket:{ticket}")
                if raw is not None:
                    decoded = json.loads(raw.decode("utf-8") if isinstance(raw, bytes) else raw)
                    return dict(decoded)
            except Exception:
                pass
        entry = self._mem.pop(ticket, None)
        if entry is None:
            return None
        data, exp = entry
        if datetime.now(UTC) > exp:
            return None
        return data


class WsConnectionManager:
    """Manages bounded per-connection send queues so slow clients never block others."""

    def __init__(self, max_connections: int, queue_maxsize: int, metrics: ApiMetrics) -> None:
        self._max_connections = max_connections
        self._queue_maxsize = queue_maxsize
        self._metrics = metrics
        self._active: dict[WebSocket, tuple[str, asyncio.Queue[str]]] = {}

    def can_accept(self) -> bool:
        return len(self._active) < self._max_connections

    def register(self, ws: WebSocket, scope: str) -> asyncio.Queue[str]:
        q: asyncio.Queue[str] = asyncio.Queue(maxsize=self._queue_maxsize)
        self._active[ws] = (scope, q)
        self._metrics.ws_active_connections.labels(scope=scope).inc()
        return q

    def unregister(self, ws: WebSocket, reason: str = "closed") -> None:
        item = self._active.pop(ws, None)
        if item is not None:
            scope, _ = item
            self._metrics.ws_active_connections.labels(scope=scope).dec()
            self._metrics.ws_disconnections_total.labels(reason=reason).inc()

    def enqueue_nonblocking(self, ws: WebSocket, message_text: str) -> bool:
        """Push to client's bounded queue; return False if full (slow consumer)."""
        item = self._active.get(ws)
        if item is None:
            return False
        _, q = item
        try:
            q.put_nowait(message_text)
            return True
        except asyncio.QueueFull:
            return False


async def _require_admin_for_workers(session: AsyncSession, user: User) -> None:
    if user.is_superuser:
        return
    admin_count = (
        await session.execute(
            select(func.count(WorkspaceMembership.id))
            .join(Role, Role.id == WorkspaceMembership.role_id)
            .where(
                WorkspaceMembership.user_id == user.id,
                func.lower(Role.name).in_(["owner", "admin"]),
            )
        )
    ).scalar_one()
    if int(admin_count) == 0:
        raise AuthorizationError("Administrator or workspace owner role required for worker stream")


@router.post("/ws/tickets", response_model=WsTicketResponse, status_code=status.HTTP_201_CREATED)
async def create_ws_ticket(
    payload: WsTicketRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> WsTicketResponse:
    workspace_id: uuid.UUID | None = None
    if payload.scope == "workspace":
        if payload.resource_id is None:
            raise AuthorizationError("workspace_id is required")
        await WorkspaceService.require_permission(
            session, payload.resource_id, current_user.id, Permission.RUNS_READ
        )
        workspace_id = payload.resource_id
    elif payload.scope in {"run", "run_logs"}:
        if payload.resource_id is None:
            raise AuthorizationError("run_id is required")
        run = await RunService.get_run_by_id(session, payload.resource_id)
        perm = Permission.LOGS_READ if payload.scope == "run_logs" else Permission.RUNS_READ
        await WorkspaceService.require_permission(session, run.workspace_id, current_user.id, perm)
        workspace_id = run.workspace_id
    elif payload.scope == "workers":
        await _require_admin_for_workers(session, current_user)

    ticket_store: WsTicketStore = request.app.state.ws_tickets
    ticket = await ticket_store.mint(
        {
            "user_id": str(current_user.id),
            "scope": payload.scope,
            "resource_id": str(payload.resource_id) if payload.resource_id else None,
            "workspace_id": str(workspace_id) if workspace_id else None,
        }
    )
    return WsTicketResponse(ticket=ticket, expires_in=settings.ws_ticket_ttl_seconds)


async def _authenticate_ws(
    ws: WebSocket,
    *,
    expected_scope: WsScope,
    expected_resource_id: uuid.UUID | None,
    ticket_param: str | None,
) -> dict[str, Any] | None:
    settings: Settings = ws.app.state.settings
    origin = ws.headers.get("origin")
    if origin is not None and origin not in settings.cors_origins:
        await ws.close(code=1008, reason="Origin not allowed")
        return None

    ticket_str = ticket_param
    if not ticket_str:
        try:
            raw = await asyncio.wait_for(ws.receive_text(), timeout=5.0)
            auth_msg = json.loads(raw)
            if isinstance(auth_msg, dict) and auth_msg.get("type") == "auth":
                ticket_str = str(auth_msg.get("ticket") or "")
        except Exception:
            await ws.close(code=1008, reason="Authentication required")
            return None

    if not ticket_str:
        await ws.close(code=1008, reason="Authentication required")
        return None

    ticket_store: WsTicketStore = ws.app.state.ws_tickets
    claims = await ticket_store.consume(ticket_str)
    if claims is None or claims.get("scope") != expected_scope:
        ws.app.state.metrics.auth_failures_total.labels(reason="ws_invalid_ticket").inc()
        logger.warning("ws_auth_failed")
        await ws.close(code=1008, reason="Invalid or expired ticket")
        return None

    exp_res = str(expected_resource_id) if expected_resource_id else None
    if claims.get("resource_id") != exp_res:
        ws.app.state.metrics.auth_failures_total.labels(reason="ws_scope_mismatch").inc()
        await ws.close(code=1008, reason="Ticket scope mismatch")
        return None
    return claims


async def _stream_events(
    ws: WebSocket,
    *,
    scope: WsScope,
    resource_id: uuid.UUID | None,
    channel: str,
    after_seq: int,
    ticket: str | None,
) -> None:
    manager: WsConnectionManager = ws.app.state.ws_manager
    if not manager.can_accept():
        await ws.close(code=1013, reason="Server connection limit reached")
        return

    await ws.accept()
    claims = await _authenticate_ws(
        ws,
        expected_scope=scope,
        expected_resource_id=resource_id,
        ticket_param=ticket,
    )
    if claims is None:
        return

    db: DatabaseManager = ws.app.state.db_manager
    settings: Settings = ws.app.state.settings
    redis: Redis | None = ws.app.state.redis_client
    user_id = uuid.UUID(claims["user_id"])
    workspace_id = uuid.UUID(claims["workspace_id"]) if claims.get("workspace_id") else None

    queue = manager.register(ws, scope)
    logger.info("ws_connected")

    last_seq = after_seq
    stop_event = asyncio.Event()

    async def _replay_missing() -> None:
        nonlocal last_seq
        async with db.session() as session:
            if scope == "run_logs" and resource_id is not None:
                stmt = (
                    select(TaskExecutionLog)
                    .where(
                        TaskExecutionLog.workflow_run_id == resource_id,
                        TaskExecutionLog.sequence > last_seq,
                    )
                    .order_by(TaskExecutionLog.sequence.asc())
                    .limit(min(200, settings.ws_queue_maxsize))
                )
                logs = list((await session.execute(stmt)).scalars().all())
                for log in logs:
                    payload = json.dumps(
                        {
                            "type": "log",
                            "sequence": log.sequence,
                            "level": log.level,
                            "event_type": log.event_type,
                            "message": log.message,
                            "task_run_id": str(log.task_run_id) if log.task_run_id else None,
                            "created_at": log.created_at.isoformat(),
                        }
                    )
                    if not manager.enqueue_nonblocking(ws, payload):
                        logger.warning("ws_slow_client_dropped")
                        stop_event.set()
                        return
                    last_seq = max(last_seq, log.sequence)
            else:
                ev_stmt = select(ExecutionEvent).where(ExecutionEvent.sequence > last_seq)
                if scope == "run" and resource_id is not None:
                    ev_stmt = ev_stmt.where(ExecutionEvent.workflow_run_id == resource_id)
                elif scope == "workspace" and workspace_id is not None:
                    ev_stmt = ev_stmt.where(ExecutionEvent.workspace_id == workspace_id)
                elif scope == "workers":
                    ev_stmt = ev_stmt.where(ExecutionEvent.stream_key == "workers:global")
                ev_stmt = ev_stmt.order_by(ExecutionEvent.sequence.asc()).limit(
                    min(200, settings.ws_queue_maxsize)
                )
                events = list((await session.execute(ev_stmt)).scalars().all())
                for ev in events:
                    msg = LifecycleEventMessage.model_validate(ev)
                    if not manager.enqueue_nonblocking(ws, msg.model_dump_json()):
                        logger.warning("ws_slow_client_dropped")
                        stop_event.set()
                        return
                    last_seq = max(last_seq, ev.sequence)

    async def _sender_loop() -> None:
        try:
            while not stop_event.is_set():
                try:
                    msg_text = await asyncio.wait_for(
                        queue.get(), timeout=settings.ws_heartbeat_interval_seconds
                    )
                    await ws.send_text(msg_text)
                except TimeoutError:
                    await ws.send_text(
                        json.dumps({"type": "ping", "ts": datetime.now(UTC).isoformat()})
                    )
        except Exception:
            stop_event.set()

    async def _redis_listener() -> None:
        nonlocal last_seq
        if redis is None:
            return
        pubsub = redis.pubsub()
        try:
            await pubsub.subscribe(channel)
            while not stop_event.is_set():
                raw = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                if raw is None:
                    await asyncio.sleep(0.05)
                    continue
                if scope == "run_logs":
                    await _replay_missing()
                    continue
                data_str = (
                    raw["data"].decode("utf-8")
                    if isinstance(raw["data"], bytes)
                    else str(raw["data"])
                )
                try:
                    parsed = json.loads(data_str)
                    seq = int(parsed.get("sequence", 0))
                except Exception:
                    continue
                if seq > last_seq:
                    if not manager.enqueue_nonblocking(ws, data_str):
                        logger.warning("ws_slow_client_dropped")
                        stop_event.set()
                        return
                    last_seq = seq
        except Exception:
            # Redis outage degrades gracefully to DB polling in _reconcile_loop
            pass
        finally:
            with suppress(Exception):
                await pubsub.unsubscribe(channel)
                await pubsub.aclose()  # type: ignore[no-untyped-call]

    async def _reconcile_loop() -> None:
        while not stop_event.is_set():
            await asyncio.sleep(2.0)
            if stop_event.is_set():
                return
            try:
                async with db.session() as session:
                    if workspace_id is not None:
                        await WorkspaceService.get_membership_role(session, workspace_id, user_id)
                await _replay_missing()
            except AuthorizationError:
                stop_event.set()
                with suppress(Exception):
                    await ws.close(code=1008, reason="Workspace access revoked")
                return
            except Exception:
                pass

    await _replay_missing()
    sender_task = asyncio.create_task(_sender_loop())
    redis_task = asyncio.create_task(_redis_listener())
    reconcile_task = asyncio.create_task(_reconcile_loop())

    disconnect_reason = "closed"
    try:
        while not stop_event.is_set():
            try:
                client_msg = await asyncio.wait_for(ws.receive_text(), timeout=5.0)
                if client_msg == "ping":
                    manager.enqueue_nonblocking(ws, json.dumps({"type": "pong"}))
            except TimeoutError:
                continue
    except WebSocketDisconnect:
        disconnect_reason = "client_disconnect"
    except Exception:
        disconnect_reason = "error"
    finally:
        stop_event.set()
        for t in (sender_task, redis_task, reconcile_task):
            t.cancel()
        await asyncio.gather(sender_task, redis_task, reconcile_task, return_exceptions=True)
        manager.unregister(ws, reason=disconnect_reason)
        logger.info("ws_disconnected")


@router.websocket("/ws/workspaces/{workspace_id}")
async def ws_workspace(
    ws: WebSocket,
    workspace_id: uuid.UUID,
    ticket: str | None = Query(default=None),
    after_seq: int = Query(default=0, ge=0),
) -> None:
    prefix: str = ws.app.state.settings.redis_channel_prefix
    await _stream_events(
        ws,
        scope="workspace",
        resource_id=workspace_id,
        channel=f"{prefix}:workspace:{workspace_id}",
        after_seq=after_seq,
        ticket=ticket,
    )


@router.websocket("/ws/runs/{run_id}")
async def ws_run(
    ws: WebSocket,
    run_id: uuid.UUID,
    ticket: str | None = Query(default=None),
    after_seq: int = Query(default=0, ge=0),
) -> None:
    prefix: str = ws.app.state.settings.redis_channel_prefix
    await _stream_events(
        ws,
        scope="run",
        resource_id=run_id,
        channel=f"{prefix}:run:{run_id}",
        after_seq=after_seq,
        ticket=ticket,
    )


@router.websocket("/ws/runs/{run_id}/logs")
async def ws_run_logs(
    ws: WebSocket,
    run_id: uuid.UUID,
    ticket: str | None = Query(default=None),
    after_seq: int = Query(default=0, ge=0),
) -> None:
    prefix: str = ws.app.state.settings.redis_channel_prefix
    await _stream_events(
        ws,
        scope="run_logs",
        resource_id=run_id,
        channel=f"{prefix}:run:{run_id}",
        after_seq=after_seq,
        ticket=ticket,
    )


@router.websocket("/ws/workers")
async def ws_workers(
    ws: WebSocket,
    ticket: str | None = Query(default=None),
    after_seq: int = Query(default=0, ge=0),
) -> None:
    prefix: str = ws.app.state.settings.redis_channel_prefix
    await _stream_events(
        ws,
        scope="workers",
        resource_id=None,
        channel=f"{prefix}:workers",
        after_seq=after_seq,
        ticket=ticket,
    )
