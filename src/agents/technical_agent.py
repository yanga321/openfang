"""Technical-analysis agent.

Combines the indicator bundle (trend, momentum, volatility) and swing
levels into a single weighted vote. Follows the scoring rules described
in section 2.2.1 of the plan.
"""

from __future__ import annotations

from ..analysis.indicators import IndicatorBundle, IndicatorEngine
from ..analysis.patterns import PatternDetector
from ..analysis.signals import SignalVote
from .base_agent import AgentContext, BaseAgent


class TechnicalAnalysisAgent(BaseAgent):
    name = "technical"

    def __init__(self, weight: float = 0.30):
        super().__init__(weight=weight)
        self.engine = IndicatorEngine()
        self.pd = PatternDetector()

    async def analyze(self, ctx: AgentContext) -> SignalVote:
        df = ctx.candles
        if df is None or df.empty:
            return self._hold("No candle data available.")

        bundle: IndicatorBundle = ctx.indicator_bundle or self.engine.compute(df)
        ctx.indicator_bundle = bundle
        if bundle.close == 0.0:
            return self._hold("Insufficient history for indicators.")

        # Core composite score -3..+3
        total = bundle.trend_score + bundle.momentum_score

        # Price vs Bollinger Bands
        if bundle.close <= bundle.bb_lower:
            total += 0.5
        elif bundle.close >= bundle.bb_upper:
            total -= 0.5

        # Swing levels
        levels = self.pd.swing_levels(df)
        if levels:
            if levels["to_support_pct"] < 0.001:
                total += 0.4
            if levels["to_resistance_pct"] < 0.001:
                total -= 0.4

        # Direction
        if total > 0.5:
            direction = "CALL"
        elif total < -0.5:
            direction = "PUT"
        else:
            return self._hold(
                f"Indicators inconclusive (score={total:+.2f}, "
                f"trend={bundle.trend_score:+.2f}, mom={bundle.momentum_score:+.2f})",
                confidence=0.3,
            )

        # Map |score| (0..~3) to 0..1 confidence
        confidence = min(1.0, abs(total) / 3.0)

        reasoning = (
            f"Technical score={total:+.2f} | {bundle.summary()} | "
            f"dir={direction} conf={confidence:.2f}"
        )
        return self._vote(
            direction=direction,
            confidence=confidence,
            reasoning=reasoning,
            details={
                "score": round(total, 3),
                "rsi": round(bundle.rsi, 2),
                "macd_hist": round(bundle.macd_hist, 6),
                "adx": round(bundle.adx, 2),
                "bb_width": round(bundle.bb_width, 5),
            },
        )
