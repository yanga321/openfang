"""Market data providers.

Two implementations are provided:

* `SyntheticDataProvider` — a deterministic geometric Brownian motion
  generator used when no live market connection is available. It lets
  the bot run end-to-end (signals + risk management + Telegram) without
  any external credentials.

* `MarketDataProvider` — thin abstract interface defining the contract
  implemented by the Pocket Option WebSocket client.
"""

from __future__ import annotations

import math
import random
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import List, Optional, Protocol

import pandas as pd

from ..config.constants import TIMEFRAME_SECONDS, Timeframe
from ..utils import get_logger

log = get_logger("data")


@dataclass
class Candle:
    """OHLCV candle."""

    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0

    def to_dict(self) -> dict:
        return {
            "timestamp": self.timestamp.isoformat(),
            "open": self.open,
            "high": self.high,
            "low": self.low,
            "close": self.close,
            "volume": self.volume,
        }


class MarketDataProvider(ABC):
    """Interface for any market-data source."""

    @abstractmethod
    async def get_candles(
        self,
        asset: str,
        timeframe: Timeframe | str,
        count: int = 200,
    ) -> List[Candle]:
        """Return the last `count` candles for the given asset/timeframe."""

    @abstractmethod
    async def get_price(self, asset: str) -> float:
        """Return the latest traded price."""

    @abstractmethod
    async def get_payout(self, asset: str) -> float:
        """Return the platform payout rate (0..1)."""


class SyntheticDataProvider(MarketDataProvider):
    """Deterministic GBM candle generator. Great for local dev & tests."""

    def __init__(self, seed: int = 42, mu: float = 0.0, sigma: float = 0.0015):
        self._rng = random.Random(seed)
        self._mu = mu
        self._sigma = sigma
        self._last_prices: dict[str, float] = {}

    def _asset_seed_price(self, asset: str) -> float:
        # Stable-looking starting price around 1.0, varied per asset.
        base = 1.0 + (abs(hash(asset)) % 1000) / 10000
        return round(base, 5)

    async def get_candles(
        self,
        asset: str,
        timeframe: Timeframe | str,
        count: int = 200,
    ) -> List[Candle]:
        tf = Timeframe(timeframe) if isinstance(timeframe, str) else timeframe
        step = TIMEFRAME_SECONDS[tf]
        now = datetime.now(timezone.utc).replace(microsecond=0)
        start_price = self._asset_seed_price(asset)

        rng = random.Random(f"{asset}:{tf.value}:{count}")
        candles: List[Candle] = []
        price = start_price
        for i in range(count):
            ts = now - timedelta(seconds=step * (count - i))
            drift = self._mu - 0.5 * self._sigma * self._sigma
            shock = self._sigma * rng.gauss(0.0, 1.0)
            ret = drift + shock
            new_close = max(1e-5, price * math.exp(ret))
            high = max(price, new_close) * (1 + abs(rng.gauss(0, self._sigma / 2)))
            low = min(price, new_close) * (1 - abs(rng.gauss(0, self._sigma / 2)))
            volume = abs(rng.gauss(1000, 200))
            candles.append(
                Candle(
                    timestamp=ts,
                    open=round(price, 5),
                    high=round(high, 5),
                    low=round(low, 5),
                    close=round(new_close, 5),
                    volume=round(volume, 2),
                )
            )
            price = new_close
        self._last_prices[asset] = price
        return candles

    async def get_price(self, asset: str) -> float:
        if asset not in self._last_prices:
            candles = await self.get_candles(asset, Timeframe.M1, count=50)
            self._last_prices[asset] = candles[-1].close
        return self._last_prices[asset]

    async def get_payout(self, asset: str) -> float:
        # Simulate Pocket Option payouts between 0.70 and 0.92
        rng = random.Random(asset)
        return round(0.80 + rng.uniform(-0.05, 0.12), 2)


def candles_to_dataframe(candles: List[Candle]) -> pd.DataFrame:
    """Convert a list of Candle to a pandas DataFrame indexed by timestamp."""
    if not candles:
        return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])
    df = pd.DataFrame([c.to_dict() for c in candles])
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    df = df.set_index("timestamp").sort_index()
    return df
