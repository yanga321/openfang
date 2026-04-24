"""Harmonic-pattern agent (Gartley / Butterfly / Bat / Crab)."""

from __future__ import annotations

from ..analysis.patterns import PatternDetector
from ..analysis.signals import SignalVote
from .base_agent import AgentContext, BaseAgent


class HarmonicAgent(BaseAgent):
    name = "harmonic"

    def __init__(self, weight: float = 0.10):
        super().__init__(weight=weight)
        self.detector = PatternDetector()

    async def analyze(self, ctx: AgentContext) -> SignalVote:
        df = ctx.candles
        if df is None or len(df) < 60:
            return self._hold("Not enough bars for harmonic scan.", 0.1)

        hits = self.detector.detect_harmonics(df)
        if not hits:
            return self._hold("No harmonic patterns detected.", 0.2)

        # Use the most recent hit
        hits.sort(key=lambda h: h.index, reverse=True)
        best = hits[0]
        return self._vote(
            best.direction,
            best.confidence,
            f"Harmonic {best.name} detected at index {best.index} -> {best.direction}",
            details={"name": best.name, "idx": best.index},
        )
