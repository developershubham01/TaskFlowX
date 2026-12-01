"""Standalone distributed worker process entrypoint (Phase 07)."""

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
from app.messaging.broker import RabbitMQBroker
from app.worker.service import WorkerService

logger = logging.getLogger("taskflowx.worker")


async def _start_health_server(
    worker: WorkerService, broker: RabbitMQBroker, host: str, port: int
) -> asyncio.Server:
    async def handle_client(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            raw_line = await asyncio.wait_for(reader.readline(), timeout=2.0)
            request_line = raw_line.decode("ascii", errors="ignore")
            path = request_line.split(" ")[1] if " " in request_line else "/health"
            if path == "/metrics":
                body = worker.metrics.to_prometheus_text(worker.worker_key).encode("utf-8")
                content_type = "text/plain; version=0.0.4; charset=utf-8"
                status_line = "HTTP/1.1 200 OK"
            else:
                healthy = broker.is_connected and not worker.draining
                status_line = "HTTP/1.1 200 OK" if healthy else "HTTP/1.1 503 Service Unavailable"
                body = json.dumps(
                    {
                        "status": "alive" if healthy else "draining",
                        "worker_key": worker.worker_key,
                        "metrics": worker.metrics.to_dict(),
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


async def run_worker(settings: Settings | None = None) -> None:
    config = settings or get_settings()
    configure_logging(config.log_level)

    db = DatabaseManager(config)
    broker = RabbitMQBroker(config, prefetch_count=config.worker_prefetch_count)
    worker = WorkerService(config)
    stop_event = asyncio.Event()
    in_flight: set[asyncio.Task[None]] = set()

    def _trigger_shutdown() -> None:
        worker.draining = True
        stop_event.set()
        logger.info("worker_draining")

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, _trigger_shutdown)
        except NotImplementedError:
            signal.signal(sig, lambda *_: _trigger_shutdown())

    try:
        await broker.connect()
        await worker.register_or_heartbeat(db)
    except Exception:
        pass

    server = await _start_health_server(
        worker, broker, host="0.0.0.0", port=config.worker_health_port
    )
    logger.info("worker_started")

    async def _heartbeat_loop() -> None:
        while not stop_event.is_set():
            try:
                await worker.register_or_heartbeat(db)
            except Exception:
                pass
            try:
                await asyncio.wait_for(
                    stop_event.wait(), timeout=config.worker_heartbeat_interval_seconds
                )
            except TimeoutError:
                continue

    hb_task = asyncio.create_task(_heartbeat_loop())

    try:
        while not stop_event.is_set():
            if worker.metrics.active_tasks >= config.worker_concurrency:
                await asyncio.sleep(0.05)
                continue
            try:
                msg = await worker.poll_one_message(broker)
            except Exception:
                await asyncio.sleep(0.5)
                continue
            if msg is None:
                await asyncio.sleep(0.1)
                continue

            worker.metrics.active_tasks += 1

            async def _run_msg(m: object = msg) -> None:
                try:
                    await worker.process_incoming(db, broker, m)  # type: ignore[arg-type]
                finally:
                    worker.metrics.active_tasks = max(0, worker.metrics.active_tasks - 1)

            task = asyncio.create_task(_run_msg())
            in_flight.add(task)
            task.add_done_callback(in_flight.discard)
    finally:
        if in_flight:
            await asyncio.gather(*in_flight, return_exceptions=True)
        hb_task.cancel()
        try:
            await hb_task
        except asyncio.CancelledError:
            pass
        server.close()
        await server.wait_closed()
        try:
            await worker.register_or_heartbeat(db, status_override=WorkerStatus.OFFLINE)
        except Exception:
            pass
        worker.executor.shutdown()
        await broker.close()
        await db.dispose()
        logger.info("worker_stopped")


def main() -> None:
    asyncio.run(run_worker(), loop_factory=create_event_loop)


if __name__ == "__main__":
    main()
