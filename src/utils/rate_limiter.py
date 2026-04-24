"""Token-bucket style rate limiter built on top of :mod:`src.utils.cache`.

Used to enforce per-user Telegram command limits (e.g. /signal cannot be spammed
more than 1 req/sec per user) and per-asset broker rate limits so the Pocket
Option WebSocket does not get flooded on aggressive polling.

The implementation is a sliding-window counter: for each request we
``INCR cache_key`` with a TTL equal to the window; if the counter exceeds the
limit we raise :class:`RateLimitExceeded` so the caller can translate it to an
HTTP 429 or a Telegram error message.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

from .cache import AsyncCache
from .exceptions import RateLimitExceeded
from .security import hash_token


@dataclass(frozen=True)
class RateLimit:
    max_requests: int
    window_seconds: int

    def __post_init__(self) -> None:
        if self.max_requests <= 0 or self.window_seconds <= 0:
            raise ValueError("RateLimit values must be positive.")


class RateLimiter:
    """Sliding-window rate limiter backed by an :class:`AsyncCache`."""

    def __init__(self, cache: AsyncCache, secret: str, namespace: str = "omega:rl") -> None:
        if not secret:
            secret = "omega-default-hmac-secret"
        self._cache = cache
        self._secret = secret
        self._namespace = namespace

    def _key(self, bucket: str, subject: str) -> str:
        window = int(time.time())
        digest = hash_token(f"{bucket}:{subject}", self._secret)[:16]
        return f"{self._namespace}:{bucket}:{digest}:{window}"

    async def acquire(self, bucket: str, subject: str, limit: RateLimit) -> int:
        """Increment the counter and raise if the limit is exceeded.

        Returns the current counter value. Callers normally do not need it but
        it is handy for exposing ``X-RateLimit-Remaining`` style headers.
        """
        window_key = f"{self._namespace}:{bucket}:{hash_token(subject, self._secret)[:16]}"
        current = await self._cache.incr(window_key, ttl=limit.window_seconds)
        if current > limit.max_requests:
            raise RateLimitExceeded(
                f"Rate limit exceeded for {bucket}: "
                f"{current}/{limit.max_requests} per {limit.window_seconds}s",
                code="RATE_LIMIT_EXCEEDED",
                context={
                    "bucket": bucket,
                    "limit": limit.max_requests,
                    "window_seconds": limit.window_seconds,
                    "observed": current,
                },
            )
        return current
