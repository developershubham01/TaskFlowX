"""Standalone asynchronous DAG & Cron Scheduler process entrypoint."""

from __future__ import annotations

import asyncio
import json
import logging
import signal

from app.core.config import Settings, get_settings
from app.core.event_loop import create_event_loop
from app.core.logging import configure_logging
from app.db.models import WorkerStatus
from app.db.session import DatabaseManager
from app.scheduler.service import SchedulerService

logger = logging.getLogger("taskflowx.scheduler")


async def _start_health_server(scheduler: SchedulerService, host: str, port: int) -> asyncio.Server:
    async def handle_client(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            raw_line = await asyncio.wait_for(reader.readline(), timeout=2.0)
            request_line = raw_line.decode("ascii", errors="ignore")
            path = request_line.split(" ")[1] if " " in request_line else "/health"

            if path == "/metrics":
                body = scheduler.metrics.to_prometheus_text(scheduler.instance_id).encode("utf-8")
                content_type = "text/plain; version=0.0.4; charset=utf-8"
            else:
                body = json.dumps(
                    {
                        "status": "alive",
                        "instance_id": scheduler.instance_id,
                        "metrics": scheduler.metrics.to_dict(),
                    }
                ).encode("utf-8")
                content_type = "application/json"

            header = (
                f"HTTP/1.1 200 OK\r\n"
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


async def run_scheduler(settings: Settings | None = None) -> None:
    config = settings or get_settings()
    configure_logging(config.log_level)

    db = DatabaseManager(config)
    scheduler = SchedulerService(config)
    stop_event = asyncio.Event()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:
            signal.signal(sig, lambda *_: stop_event.set())

    server = await _start_health_server(
        scheduler, host="0.0.0.0", port=config.scheduler_health_port
    )
    logger.info("scheduler_started")

    try:
        while not stop_event.is_set():
            try:
                await scheduler.run_tick(db)
            except Exception:
                # Error already logged & counted in run_tick; continue after backoff.
                pass
            try:
                await asyncio.wait_for(
                    stop_event.wait(), timeout=config.scheduler_poll_interval_seconds
                )
            except TimeoutError:
                continue
    finally:
        server.close()
        await server.wait_closed()
        try:
            async with db.transaction() as session:
                await scheduler._record_heartbeat(session, WorkerStatus.OFFLINE)
        except Exception:
            pass
        await db.dispose()
        logger.info("scheduler_stopped")


def main() -> None:
    asyncio.run(run_scheduler(), loop_factory=create_event_loop)


if __name__ == "__main__":
    main()
