"""Global pytest fixtures for Project Omega.

Responsibilities:

* Force the ``testing`` environment so Pydantic validators relax production
  constraints and do not require a Telegram token.
* Provide deterministic synthetic candle builders used across unit tests.
* Provide reusable async fixtures for the cache / rate-limiter / ensemble.
"""

from __future__ import annotations

import math
import os
import random
from pathlib import Path
from typing import List

import pytest

# Ensure the project root is on the path even when running from tests/
ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("ENVIRONMENT", "testing")
os.environ.setdefault("TELEGRAM_BOT_TOKEN", "test-token")
os.environ.setdefault("ADMIN_USER_ID", "1")
os.environ.setdefault("ENCRYPTION_KEY", "unit-test-encryption-key-placeholder")
os.environ.setdefault("JWT_SECRET", "unit-test-jwt-secret")
os.environ.setdefault("DATABASE_URL", f"sqlite+aiosqlite:///{ROOT / 'data' / 'test.db'}")

from src.api.data_providers import Candle  # noqa: E402


# -------------------- Candle fixtures --------------------

def _gbm_candles(
    n: int, *, base_price: float = 1.10, drift: float = 0.00005, vol: float = 0.0005, seed: int = 7
) -> List[Candle]:
    rng = random.Random(seed)
    candles: List[Candle] = []
    price = base_price
    ts = 1_700_000_000.0
    for _ in range(n):
        step = rng.gauss(drift, vol)
        open_p = price
        close_p = price * math.exp(step)
        high_p = max(open_p, close_p) * (1 + abs(rng.gauss(0, 0.0002)))
        low_p = min(open_p, close_p) * (1 - abs(rng.gauss(0, 0.0002)))
        candles.append(Candle(
            timestamp=ts, open=open_p, high=high_p, low=low_p, close=close_p, volume=1000.0
        ))
        price = close_p
        ts += 60.0
    return candles


@pytest.fixture
def make_candles():
    """Factory fixture so tests can specify length/seed inline."""
    return _gbm_candles


@pytest.fixture
def synthetic_candles():
    return _gbm_candles(300, seed=42)
