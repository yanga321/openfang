"""Candlestick-pattern agent (short-term reversals/continuations)."""

from __future__ import annotations

from collections import Counter
from typing import Dict

from ..analysis.patterns import PatternDetector
from ..analysis.signals import SignalVote
from .base_agent import AgentContext, BaseAgent


class PatternAgent(BaseAgent):
    name = "pattern"

    def __init__(self, weight: float = 0.15, lookback: int = 20):
        super().__init__(weight=weight)
        self.lookback = lookback
        self.detector = PatternDetector()

    async def analyze(self, ctx: AgentContext) -> SignalVote:
        df = ctx.candles
        if df is None or len(df) < 5:
            return self._hold("Insufficient candles for pattern detection.")

        tail = df.tail(self.lookback)
        hits = self.detector.detect_candlesticks(tail)
        ctx.patterns = hits
        if not hits:
            return self._hold("No candlestick patterns detected.", 0.2)

        # Only consider hits that occurred on the last 3 bars.
        recent = [h for h in hits if h.index >= len(tail) - 3]
        if not recent:
            return self._hold("Patterns exist but are stale.", 0.25)

        counts = Counter(h.direction for h in recent)
        call_conf = sum(h.confidence for h in recent if h.direction == "CALL")
        put_conf = sum(h.confidence for h in recent if h.direction == "PUT")

        if call_conf == put_conf == 0:
            return self._hold("Only neutral patterns detected.", 0.25)

        if call_conf > put_conf:
            direction = "CALL"
            winning = call_conf
            losing = put_conf
        else:
            direction = "PUT"
            winning = put_conf
            losing = call_conf

        total = winning + losing + 1e-9
        confidence = min(1.0, winning / total)

        names = ", ".join(h.name for h in recent)
        reasoning = (
            f"Patterns found: {names}. "
            f"{direction} confidence {confidence:.2f} (counts={dict(counts)})."
        )
        return self._vote(
            direction,
            confidence,
            reasoning,
            details={"hits": [h.name for h in recent]},
        )
