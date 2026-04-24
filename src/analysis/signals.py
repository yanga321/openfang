"""Canonical signal & vote data classes used across agents and the ensemble."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


@dataclass
class SignalVote:
    """Output of a single agent."""

    agent: str
    direction: str          # "CALL" / "PUT" / "HOLD"
    confidence: float       # 0..1
    reasoning: str = ""
    details: Dict[str, Any] = field(default_factory=dict)


@dataclass
class Signal:
    """Aggregated trading signal that reaches the execution layer."""

    asset: str
    timeframe: str
    direction: str
    confidence: float
    expiry_seconds: int = 300
    regime: Optional[str] = None
    strategy: Optional[str] = None
    price_at_signal: Optional[float] = None
    votes: List[SignalVote] = field(default_factory=list)
    reasoning: str = ""
    created_at: datetime = field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "asset": self.asset,
            "timeframe": self.timeframe,
            "direction": self.direction,
            "confidence": round(self.confidence, 4),
            "expiry_seconds": self.expiry_seconds,
            "regime": self.regime,
            "strategy": self.strategy,
            "price_at_signal": self.price_at_signal,
            "reasoning": self.reasoning,
            "votes": [
                {
                    "agent": v.agent,
                    "direction": v.direction,
                    "confidence": round(v.confidence, 4),
                    "reasoning": v.reasoning,
                }
                for v in self.votes
            ],
            "created_at": self.created_at.isoformat(),
        }
