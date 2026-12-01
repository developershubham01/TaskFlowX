"""JSON logs containing allowlisted metadata, never request bodies or raw exceptions."""

import json
import logging
import logging.config
from datetime import UTC, datetime

EVENTS = {
    "service_started",
    "service_stopped",
    "request_completed",
    "request_failed",
    "auth_registered",
    "auth_login_succeeded",
    "auth_login_failed",
    "auth_token_refreshed",
    "auth_token_reuse_detected",
    "auth_logged_out",
    "auth_password_changed",
    "auth_rate_limited",
    "rate_limiter_unavailable",
    "scheduler_started",
    "scheduler_stopped",
    "scheduler_tick_completed",
    "scheduler_tick_failed",
    "scheduler_task_dispatched",
    "scheduler_cron_triggered",
    "scheduler_retry_queued",
    "scheduler_run_completed",
    "scheduler_lease_recovered",
    "dispatcher_started",
    "dispatcher_stopped",
    "dispatcher_published",
    "dispatcher_publish_failed",
    "dispatcher_dead_lettered",
    "worker_started",
    "worker_draining",
    "worker_stopped",
    "worker_task_started",
    "worker_task_succeeded",
    "worker_task_failed",
    "worker_task_retried",
    "worker_task_timed_out",
    "worker_task_cancelled",
    "worker_duplicate_ignored",
    "worker_stale_attempt_fenced",
    "worker_dead_lettered",
    "relay_started",
    "relay_stopped",
    "relay_published",
    "relay_publish_failed",
    "ws_connected",
    "ws_disconnected",
    "ws_auth_failed",
    "ws_slow_client_dropped",
}


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        # Untrusted library messages may contain credentials, URLs or SQL parameters.
        # Keep their origin/level; intentionally omit their free-form text and traceback.
        event = (
            record.msg if isinstance(record.msg, str) and record.msg in EVENTS else "library_log"
        )
        payload: dict[str, object] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "event": event,
        }
        for key in ("request_id", "status_code", "duration_ms"):
            if hasattr(record, key):
                payload[key] = getattr(record, key)
        return json.dumps(payload)


def configure_logging(level: str) -> None:
    logging.config.dictConfig(
        {
            "version": 1,
            "disable_existing_loggers": False,
            "formatters": {"json": {"()": JsonFormatter}},
            "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "json"}},
            "root": {"handlers": ["console"], "level": level},
            "loggers": {
                "uvicorn": {"handlers": [], "propagate": True},
                "uvicorn.error": {"handlers": [], "propagate": True},
                "uvicorn.access": {"handlers": [], "propagate": False},
            },
        }
    )
