"""JSON logs containing allowlisted metadata, never request bodies or raw exceptions."""

import json
import logging
import logging.config
from datetime import UTC, datetime

EVENTS = {"service_started", "service_stopped", "request_completed", "request_failed"}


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
