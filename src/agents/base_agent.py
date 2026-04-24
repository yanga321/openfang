"""Base classes shared by every specialized AI agent."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, Optional

import pandas as pd

from ..analysis.signals import SignalVote
from ..utils import get_logger


@dataclass
class AgentContext:
    """Immutable per-request context passed to every agent.

    Members are optional so each agent can inspect the subset it needs
    without having to pre-compute them.
    """

    asset: str
    timeframe: str
    candles: pd.DataFrame                      # OHLCV DataFrame
    indicator_bundle: Optional[Any] = None     # analysis.indicators.IndicatorBundle
    patterns: Any = None                       # list[PatternHit] or None
    regime: Optional[str] = None
    price: Optional[float] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


class BaseAgent(ABC):
    """Base class for every agent plugged into the coordinator."""

    #: Human-readable name used in breakdowns / logs. Subclasses should override.
    name: str = "base"

    def __init__(self, weight: float = 1.0, enabled: bool = True):
        self.weight = float(weight)
        self.enabled = bool(enabled)
        self.log = get_logger(f"agent.{self.name}")

    @abstractmethod
    async def analyze(self, ctx: AgentContext) -> SignalVote:
        """Produce a SignalVote from the given market context."""

    # ---------------- Convenience for subclasses -------------------

    def _hold(self, reason: str, confidence: float = 0.0) -> SignalVote:
        return SignalVote(agent=self.name, direction="HOLD", confidence=confidence, reasoning=reason)

    def _vote(
        self,
        direction: str,
        confidence: float,
        reasoning: str,
        details: Optional[Dict[str, Any]] = None,
    ) -> SignalVote:
        direction = direction.upper()
        if direction not in ("CALL", "PUT", "HOLD"):
            direction = "HOLD"
        confidence = max(0.0, min(1.0, float(confidence)))
        return SignalVote(
            agent=self.name,
            direction=direction,
            confidence=confidence,
            reasoning=reasoning,
            details=details or {},
        )
