"""Dynamic strategy rotation based on market regime.

Selects one of MOMENTUM, MEAN_REVERSION, BREAKOUT, RANGE_TRADING depending on
indicators computed from the candle bundle. The selected strategy drives
which agents the coordinator emphasises and which multi-timeframe confluence
rules are applied.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List

from ..utils import get_logger

log = get_logger("strategy_rotator")

STRATEGY_MOMENTUM = "MOMENTUM"
STRATEGY_MEAN_REVERSION = "MEAN_REVERSION"
STRATEGY_BREAKOUT = "BREAKOUT"
STRATEGY_RANGE = "RANGE_TRADING"
STRATEGY_NEUTRAL = "NEUTRAL"


@dataclass(frozen=True)
class RegimeFeatures:
    hurst: float
    adx: float
    atr_ratio: float          # ATR / price
    bb_width_ratio: float     # (BB upper - lower) / price
    rsi: float


@dataclass(frozen=True)
class StrategyDecision:
    strategy: str
    reasoning: str
    agent_weight_bias: Dict[str, float]   # multiplicative bias per agent


class StrategyRotator:
    """Pure-function style rotator; safe to call from coordinator hot path."""

    def __init__(
        self,
        hurst_trend_threshold: float = 0.55,
        hurst_reversion_threshold: float = 0.45,
        adx_trend_threshold: float = 22.0,
        high_volatility_atr_ratio: float = 0.005,
        wide_bb_ratio: float = 0.025,
    ) -> None:
        self.hurst_trend_threshold = float(hurst_trend_threshold)
        self.hurst_reversion_threshold = float(hurst_reversion_threshold)
        self.adx_trend_threshold = float(adx_trend_threshold)
        self.high_volatility_atr_ratio = float(high_volatility_atr_ratio)
        self.wide_bb_ratio = float(wide_bb_ratio)

    # --------------------- Public ---------------------

    def decide(self, features: RegimeFeatures) -> StrategyDecision:
        if features.hurst > self.hurst_trend_threshold and features.adx > self.adx_trend_threshold:
            return StrategyDecision(
                strategy=STRATEGY_MOMENTUM,
                reasoning=(
                    f"Trend regime: Hurst={features.hurst:.2f}>"
                    f"{self.hurst_trend_threshold}, ADX={features.adx:.1f}>"
                    f"{self.adx_trend_threshold}."
                ),
                agent_weight_bias={
                    "technical": 1.2,
                    "ml": 1.1,
                    "harmonic": 0.8,
                    "pattern": 1.0,
                    "regime": 1.0,
                    "sentiment": 0.9,
                },
            )
        if features.hurst < self.hurst_reversion_threshold:
            return StrategyDecision(
                strategy=STRATEGY_MEAN_REVERSION,
                reasoning=f"Mean-reverting regime: Hurst={features.hurst:.2f}<{self.hurst_reversion_threshold}.",
                agent_weight_bias={
                    "technical": 0.9,
                    "ml": 1.0,
                    "harmonic": 1.2,
                    "pattern": 1.2,
                    "regime": 1.1,
                    "sentiment": 0.9,
                },
            )
        if (
            features.atr_ratio > self.high_volatility_atr_ratio
            and features.bb_width_ratio > self.wide_bb_ratio
        ):
            return StrategyDecision(
                strategy=STRATEGY_BREAKOUT,
                reasoning=(
                    f"Breakout regime: ATR%={features.atr_ratio:.4f}, "
                    f"BB width%={features.bb_width_ratio:.4f}."
                ),
                agent_weight_bias={
                    "technical": 1.1,
                    "ml": 1.0,
                    "harmonic": 0.9,
                    "pattern": 1.1,
                    "regime": 1.0,
                    "sentiment": 1.1,
                },
            )
        if features.adx < 15.0:
            return StrategyDecision(
                strategy=STRATEGY_RANGE,
                reasoning=f"Range regime: ADX={features.adx:.1f}<15, RSI={features.rsi:.1f}.",
                agent_weight_bias={
                    "technical": 1.0,
                    "ml": 0.9,
                    "harmonic": 1.1,
                    "pattern": 1.2,
                    "regime": 1.0,
                    "sentiment": 0.9,
                },
            )
        return StrategyDecision(
            strategy=STRATEGY_NEUTRAL,
            reasoning=(
                f"Mixed signals: Hurst={features.hurst:.2f}, "
                f"ADX={features.adx:.1f}, ATR%={features.atr_ratio:.4f}."
            ),
            agent_weight_bias={},
        )
