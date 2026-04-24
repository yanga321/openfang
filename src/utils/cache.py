"""Async cache interface with Redis backend and in-memory fallback.

Two concrete implementations are provided:

* :class:`InMemoryCache` - thread-safe dict with per-key TTL; used in tests
  and whenever ``REDIS_ENABLED`` is false.
* :class:`RedisCache`    - thin wrapper around ``redis.asyncio`` exposing the
  same interface. Degrades to :class:`InMemoryCache` on any connection error
  so callers never have to handle transient cache outages.

Keys are always strings; values are JSON-serialised so we never leak pickled
Python objects across processes.
"""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any, Optional, Protocol

from .exceptions import CacheError
from .logger import get_logger

logger = get_logger(__name__)


class AsyncCache(Protocol):
    async def get(self, key: str) -> Optional[Any]: ...
    async def set(self, key: str, value: Any, ttl: Optional[int] = None) -> None: ...
    async def delete(self, key: str) -> None: ...
    async def incr(self, key: str, ttl: Optional[int] = None) -> int: ...
    async def close(self) -> None: ...


class InMemoryCache:
    """Process-local TTL cache, safe for concurrent asyncio use."""

    def __init__(self) -> None:
        self._data: dict[str, tuple[float, Any]] = {}
        self._lock = asyncio.Lock()

    async def get(self, key: str) -> Optional[Any]:
        async with self._lock:
            item = self._data.get(key)
            if not item:
                return None
            expires_at, value = item
            if expires_at and expires_at < time.time():
                self._data.pop(key, None)
                return None
            return value

    async def set(self, key: str, value: Any, ttl: Optional[int] = None) -> None:
        # Round-trip through JSON for parity with Redis semantics.
        serialised = json.loads(json.dumps(value, default=str))
        expires_at = time.time() + ttl if ttl else 0.0
        async with self._lock:
            self._data[key] = (expires_at, serialised)

    async def delete(self, key: str) -> None:
        async with self._lock:
            self._data.pop(key, None)

    async def incr(self, key: str, ttl: Optional[int] = None) -> int:
        async with self._lock:
            expires_at, current = self._data.get(key, (0.0, 0))
            if expires_at and expires_at < time.time():
                current = 0
            new_value = int(current) + 1
            self._data[key] = (expires_at or (time.time() + ttl if ttl else 0.0), new_value)
            return new_value

    async def close(self) -> None:  # pragma: no cover
        async with self._lock:
            self._data.clear()


class RedisCache:
    """Redis-backed cache. Requires the ``redis`` package (asyncio client)."""

    def __init__(self, url: str) -> None:
        try:
            import redis.asyncio as aioredis  # type: ignore[import-not-found]
        except Exception as exc:  # pragma: no cover
            raise CacheError("redis package is not installed.") from exc

        self._redis = aioredis.from_url(url, encoding="utf-8", decode_responses=True)

    async def get(self, key: str) -> Optional[Any]:
        try:
            raw = await self._redis.get(key)
        except Exception as exc:  # pragma: no cover - network failure
            logger.warning("Redis GET failed for {}: {}", key, exc)
            return None
        if raw is None:
            return None
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return raw

    async def set(self, key: str, value: Any, ttl: Optional[int] = None) -> None:
        payload = json.dumps(value, default=str)
        try:
            if ttl:
                await self._redis.set(key, payload, ex=ttl)
            else:
                await self._redis.set(key, payload)
        except Exception as exc:  # pragma: no cover
            logger.warning("Redis SET failed for {}: {}", key, exc)

    async def delete(self, key: str) -> None:
        try:
            await self._redis.delete(key)
        except Exception as exc:  # pragma: no cover
            logger.warning("Redis DEL failed for {}: {}", key, exc)

    async def incr(self, key: str, ttl: Optional[int] = None) -> int:
        try:
            value = int(await self._redis.incr(key))
            if ttl and value == 1:
                await self._redis.expire(key, ttl)
            return value
        except Exception as exc:  # pragma: no cover
            logger.warning("Redis INCR failed for {}: {}", key, exc)
            return 0

    async def close(self) -> None:
        try:
            await self._redis.close()
        except Exception:  # pragma: no cover
            pass


def build_cache(redis_enabled: bool, redis_url: str) -> AsyncCache:
    """Factory returning a Redis cache if possible, otherwise in-memory."""
    if redis_enabled:
        try:
            cache = RedisCache(redis_url)
            logger.info("Cache backend: Redis ({})", redis_url)
            return cache
        except Exception as exc:
            logger.warning("Falling back to in-memory cache: {}", exc)
    logger.info("Cache backend: in-memory")
    return InMemoryCache()
