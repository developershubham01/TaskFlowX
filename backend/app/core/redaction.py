"""Secret redaction and bounded payload sanitization for logs and lifecycle events."""

from __future__ import annotations

import re
from typing import Any

_SENSITIVE_KEY_RE = re.compile(
    r"(password|passwd|secret|token|jwt|api_key|apikey|authorization|cookie|credential|dsn)",
    re.IGNORECASE,
)
_URL_CRED_RE = re.compile(r"([a-zA-Z][a-zA-Z0-9+.-]*://)([^:@/\s]+):([^@/\s]+)@")
_BEARER_RE = re.compile(r"Bearer\s+[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE)

MAX_STRING_LEN = 500
MAX_DICT_KEYS = 32
MAX_LIST_ITEMS = 32


def redact_text(value: str, *, max_len: int = MAX_STRING_LEN) -> str:
    """Redact credentials, bearer tokens, and URLs with passwords from free-form text."""
    cleaned = _URL_CRED_RE.sub(r"\1[REDACTED]:[REDACTED]@", value)
    cleaned = _BEARER_RE.sub("Bearer [REDACTED]", cleaned)
    if len(cleaned) > max_len:
        return cleaned[: max_len - 3] + "..."
    return cleaned


def sanitize_payload(obj: Any, *, depth: int = 0) -> Any:
    """Recursively redact sensitive keys and bound JSON size for safe event/log storage."""
    if depth > 4:
        return "[TRUNCATED]"
    if isinstance(obj, dict):
        sanitized: dict[str, Any] = {}
        for idx, (k, v) in enumerate(obj.items()):
            if idx >= MAX_DICT_KEYS:
                sanitized["_truncated"] = True
                break
            key_str = str(k)
            if _SENSITIVE_KEY_RE.search(key_str):
                sanitized[key_str] = "[REDACTED]"
            else:
                sanitized[key_str] = sanitize_payload(v, depth=depth + 1)
        return sanitized
    if isinstance(obj, (list, tuple)):
        return [sanitize_payload(item, depth=depth + 1) for item in list(obj)[:MAX_LIST_ITEMS]]
    if isinstance(obj, str):
        return redact_text(obj)
    if isinstance(obj, (int, float, bool)) or obj is None:
        return obj
    return redact_text(str(obj))
