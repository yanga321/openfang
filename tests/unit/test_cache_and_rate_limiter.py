"""Unit tests for the in-memory cache and rate limiter."""

from __future__ import annotations

import asyncio

import pytest

from src.utils.cache import InMemoryCache
from src.utils.exceptions import RateLimitExceeded
from src.utils.rate_limiter import RateLimit, RateLimiter


@pytest.mark.asyncio
async def test_cache_roundtrip():
    cache = InMemoryCache()
    await cache.set("k", {"x": 1})
    assert await cache.get("k") == {"x": 1}


@pytest.mark.asyncio
async def test_cache_expiry():
    cache = InMemoryCache()
    await cache.set("k", "v", ttl=1)
    await asyncio.sleep(1.2)
    assert await cache.get("k") is None


@pytest.mark.asyncio
async def test_rate_limit_blocks_after_threshold():
    rl = RateLimiter(InMemoryCache(), secret="s")
    limit = RateLimit(max_requests=2, window_seconds=5)
    assert await rl.acquire("test", "user", limit) == 1
    assert await rl.acquire("test", "user", limit) == 2
    with pytest.raises(RateLimitExceeded):
        await rl.acquire("test", "user", limit)


@pytest.mark.asyncio
async def test_rate_limit_independent_subjects():
    rl = RateLimiter(InMemoryCache(), secret="s")
    limit = RateLimit(max_requests=1, window_seconds=5)
    await rl.acquire("b", "alice", limit)
    await rl.acquire("b", "bob", limit)  # separate bucket, must not raise


def test_rate_limit_validates_values():
    with pytest.raises(ValueError):
        RateLimit(max_requests=0, window_seconds=5)
