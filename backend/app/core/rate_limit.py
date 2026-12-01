"""Redis-backed rate limiter with TTL-aware in-memory fallback on Redis outage."""

from __future__ import annotations

import logging
import time
from typing import Protocol

from redis.asyncio import Redis

logger = logging.getLogger("taskflowx.rate_limit")


class RateLimitExceededError(Exception):
    """Raised when a caller exceeds the configured request budget."""

    def __init__(self, retry_after_seconds: int) -> None:
        super().__init__("Too many requests")
        self.retry_after_seconds = retry_after_seconds


class RateLimiterBackend(Protocol):
    async def increment(self, key: str, window_seconds: int) -> tuple[int, int]: ...


class RedisRateLimiterBackend:
    """Fixed-window counter backed by Redis INCR + EXPIRE."""

    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def increment(self, key: str, window_seconds: int) -> tuple[int, int]:
        count = int(await self._redis.incr(key))
        if count == 1:
            await self._redis.expire(key, window_seconds)
        ttl = int(await self._redis.ttl(key))
        return count, max(1, ttl if ttl > 0 else window_seconds)


class InMemoryRateLimiterBackend:
    """Bounded TTL-aware in-memory rate-limit backend for tests and Redis outage fallback."""

    def __init__(self, *, max_keys: int = 10_000) -> None:
        self._entries: dict[str, tuple[int, float]] = {}
        self._max_keys = max_keys

    async def increment(self, key: str, window_seconds: int) -> tuple[int, int]:
        now = time.monotonic()
        entry = self._entries.get(key)
        if entry is None or entry[1] <= now:
            if len(self._entries) >= self._max_keys:
                expired = [k for k, (_, exp) in self._entries.items() if exp <= now]
                for k in expired:
                    del self._entries[k]
                if len(self._entries) >= self._max_keys:
                    oldest = next(iter(self._entries))
                    del self._entries[oldest]
            expires_at = now + window_seconds
            self._entries[key] = (1, expires_at)
            return 1, window_seconds

        count = entry[0] + 1
        self._entries[key] = (count, entry[1])
        remaining = max(1, int(entry[1] - now))
        return count, remaining


class RateLimiter:
    """Enforces bounded request rates and falls back to local limiting if Redis is unreachable."""

    def __init__(
        self,
        backend: RateLimiterBackend | None,
        *,
        max_attempts: int,
        window_seconds: int,
        fallback_backend: RateLimiterBackend | None = None,
    ) -> None:
        self._backend = backend
        self._max_attempts = max_attempts
        self._window_seconds = window_seconds
        self._fallback = fallback_backend or InMemoryRateLimiterBackend()

    async def check(self, scope: str, identifier: str) -> None:
        if self._backend is None:
            return
        key = f"rl:{scope}:{identifier}"
        try:
            count, ttl = await self._backend.increment(key, self._window_seconds)
        except Exception:
            # Never silently disable brute-force protection when Redis is unavailable.
            logger.warning("rate_limiter_unavailable")
            count, ttl = await self._fallback.increment(key, self._window_seconds)
        if count > self._max_attempts:
            logger.warning("auth_rate_limited")
            raise RateLimitExceededError(retry_after_seconds=ttl)
