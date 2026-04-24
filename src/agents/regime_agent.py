"""Market-regime detection agent.

Classifies the current regime as one of:
  TRENDING_UP / TRENDING_DOWN / RANGING / VOLATILE

Uses:
  * Hurst exponent to detect persistence (trend) vs mean-reversion.
  * ADX to measure trend strength.
  * Bollinger-band width for volatility.

Produces a *soft* CALL/PUT/HOLD vote — regime is primarily informative
for the coordinator and strategy rotation, but it also leans the trade
bias in strong trending regimes.
"""

from __future__ import annotations

from typing import Optional

import numpy as np
import pandas as pd

from ..analysis.indicators import IndicatorBundle, IndicatorEngine
from ..analysis.signals import SignalVote
from ..config.constants import MarketRegime
from .base_agent import AgentContext, BaseAgent


def hurst_exponent(series: np.ndarray, max_lag: int = 30) -> float:
    """Estimate the Hurst exponent via variance of lagged differences."""
    series = np.asarray(series, dtype=float)
    if len(series) < max_lag + 5:
        return 0.5
    lags = range(2, max_lag)
    tau = []
    for lag in lags:
        diff = series[lag:] - series[:-lag]
        if len(diff) == 0:
            tau.append(1e-9)
            continue
        tau.append(np.sqrt(max(1e-12, np.std(diff))))
    try:
        poly = np.polyfit(np.log(list(lags)), np.log(tau), 1)
        return float(poly[0] * 2.0)
    except Exception:
        return 0.5


class RegimeAgent(BaseAgent):
    name = "regime"

    def __init__(self, weight: float = 0.10):
        super().__init__(weight=weight)
        self.engine = IndicatorEngine()

    async def analyze(self, ctx: AgentContext) -> SignalVote:
        df = ctx.candles
        if df is None or len(df) < 60:
            return self._hold("Not enough data for regime detection.", 0.2)

        bundle: Optional[IndicatorBundle] = (
            ctx.indicator_bundle or self.engine.compute(df)
        )
        ctx.indicator_bundle = bundle

        h = hurst_exponent(df["close"].values[-200:])
        adx = bundle.adx
        vol = bundle.volatility_score
        trend = bundle.trend_score

        if h > 0.55 and adx > 20 and trend > 0.5:
            regime = MarketRegime.TRENDING_UP
            direction = "CALL"
            conf = min(1.0, 0.5 + (h - 0.5) + adx / 100.0)
        elif h > 0.55 and adx > 20 and trend < -0.5:
            regime = MarketRegime.TRENDING_DOWN
            direction = "PUT"
            conf = min(1.0, 0.5 + (h - 0.5) + adx / 100.0)
        elif h < 0.45:
            regime = MarketRegime.RANGING
            direction = "HOLD"
            conf = 0.4
        elif vol > 0.6:
            regime = MarketRegime.VOLATILE
            direction = "HOLD"
            conf = 0.3
        else:
            regime = MarketRegime.RANGING
            direction = "HOLD"
            conf = 0.3

        ctx.regime = regime.value
        reasoning = (
            f"Regime={regime.value} Hurst={h:.2f} ADX={adx:.1f} "
            f"vol={vol:.2f} trend={trend:+.2f}"
        )
        return self._vote(
            direction,
            conf,
            reasoning,
            details={"regime": regime.value, "hurst": round(h, 3), "adx": round(adx, 2)},
        )
