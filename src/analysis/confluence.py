"""Multi-timeframe confluence engine.

A signal from the ensemble is multiplied by a *confluence score* in
``[0, 1]``: the proportion of higher timeframes whose trend agrees with the
direction. This implements the "HTF alignment" rule that professional traders
use and that the architecture doc calls out for momentum/breakout strategies.

The engine is pure-function style: it accepts a mapping of timeframe label ->
candle list and returns the confluence score plus a per-timeframe breakdown.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Sequence

from ..api.data_providers import Candle

TREND_UP = "UP"
TREND_DOWN = "DOWN"
TREND_FLAT = "FLAT"


@dataclass(frozen=True)
class ConfluenceResult:
    score: float                         # 0..1
    aligned_timeframes: int
    total_timeframes: int
    breakdown: Dict[str, str] = field(default_factory=dict)


def _ema(values: Sequence[float], period: int) -> List[float]:
    if not values:
        return []
    k = 2.0 / (period + 1)
    out = [values[0]]
    for v in values[1:]:
        out.append(out[-1] + k * (v - out[-1]))
    return out


def classify_trend(candles: Iterable[Candle], fast: int = 8, slow: int = 21) -> str:
    closes = [c.close for c in candles]
    if len(closes) < slow + 2:
        return TREND_FLAT
    ema_fast = _ema(closes, fast)[-1]
    ema_slow = _ema(closes, slow)[-1]
    if ema_fast > ema_slow * 1.0005:
        return TREND_UP
    if ema_fast < ema_slow * 0.9995:
        return TREND_DOWN
    return TREND_FLAT


def compute_confluence(
    direction: str,
    timeframe_candles: Dict[str, Sequence[Candle]],
) -> ConfluenceResult:
    direction = direction.upper()
    aligned = 0
    breakdown: Dict[str, str] = {}
    for tf, candles in timeframe_candles.items():
        trend = classify_trend(list(candles))
        breakdown[tf] = trend
        if direction == "CALL" and trend == TREND_UP:
            aligned += 1
        elif direction == "PUT" and trend == TREND_DOWN:
            aligned += 1
    total = max(len(timeframe_candles), 1)
    return ConfluenceResult(
        score=aligned / total,
        aligned_timeframes=aligned,
        total_timeframes=total,
        breakdown=breakdown,
    )
