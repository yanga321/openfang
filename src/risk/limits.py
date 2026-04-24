"""Risk limit definitions and decision object."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class RiskLimits:
    """Hard limits enforced by the RiskManager before any trade."""

    max_risk_per_trade: float = 0.05
    daily_loss_limit: float = 0.10
    max_drawdown: float = 0.20
    max_consecutive_losses: int = 3
    min_payout: float = 0.75
    min_confidence: float = 0.70
    cooldown_minutes: int = 60


@dataclass
class RiskDecision:
    """Outcome of the RiskManager.evaluate() call."""

    allowed: bool
    reason: str = ""
    suggested_amount: float = 0.0
    risk_fraction: float = 0.0
    severity: str = "INFO"          # INFO | WARNING | CRITICAL
    cooldown_until: Optional[float] = None  # epoch seconds

    def __bool__(self) -> bool:  # pragma: no cover - convenience
        return self.allowed
