"""Retry eligibility and exponential backoff with bounded jitter."""

from __future__ import annotations

import random
from collections.abc import Callable
from datetime import datetime, timedelta

from app.db.base import utc_now
from app.db.models import TaskRun
from app.scheduler.state_machine import TERMINAL_TASK_STATES

DEFAULT_MAX_RETRY_DELAY_SECONDS = 3600.0
DEFAULT_JITTER_RATIO = 0.2


def is_retry_eligible(task_run: TaskRun) -> bool:
    """Return True if a failed/retry-wait task may be scheduled for another attempt."""
    if task_run.non_retryable:
        return False
    if task_run.state in TERMINAL_TASK_STATES:
        return False
    return task_run.attempt_count < task_run.max_attempts


def compute_retry_delay_seconds(
    attempt_number: int,
    base_delay_seconds: int,
    *,
    max_delay_seconds: float = DEFAULT_MAX_RETRY_DELAY_SECONDS,
    jitter_ratio: float = DEFAULT_JITTER_RATIO,
    rand_fn: Callable[[], float] = random.random,
) -> float:
    """Compute bounded exponential backoff with symmetric jitter."""
    exponent = max(0, attempt_number - 1)
    raw = float(base_delay_seconds) * (2.0**exponent)
    capped = min(max_delay_seconds, max(0.0, raw))
    if capped == 0.0 or jitter_ratio <= 0.0:
        return capped
    # Jitter in [1 - jitter_ratio, 1 + jitter_ratio], capped at max_delay_seconds
    factor = 1.0 + (rand_fn() * 2.0 - 1.0) * jitter_ratio
    return min(max_delay_seconds, max(0.0, round(capped * factor, 3)))


def compute_next_retry_at(
    task_run: TaskRun,
    *,
    now: datetime | None = None,
    max_delay_seconds: float = DEFAULT_MAX_RETRY_DELAY_SECONDS,
    jitter_ratio: float = DEFAULT_JITTER_RATIO,
    rand_fn: Callable[[], float] = random.random,
) -> datetime:
    """Calculate the UTC timestamp when the next retry attempt becomes eligible."""
    base_time = now or utc_now()
    delay = compute_retry_delay_seconds(
        max(1, task_run.attempt_count),
        task_run.retry_backoff_seconds,
        max_delay_seconds=max_delay_seconds,
        jitter_ratio=jitter_ratio,
        rand_fn=rand_fn,
    )
    return base_time + timedelta(seconds=delay)
