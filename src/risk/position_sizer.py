"""Position sizing using the fractional Kelly criterion.

For a binary option with payout `b` (decimal, e.g. 0.80 for 80% payout),
win probability `p` and loss probability `q = 1 - p`, the Kelly fraction is:

    f* = (b * p - q) / b

To avoid ruin in practice we multiply by a safety factor (kelly_fraction, default 0.25)
and clamp between a configurable min/max risk-per-trade.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..utils.validators import clamp


@dataclass
class SizingInputs:
    balance: float
    win_probability: float  # 0..1
    payout: float           # e.g. 0.80
    min_risk: float = 0.005
    max_risk: float = 0.05
    kelly_fraction: float = 0.25


@dataclass
class SizingResult:
    amount: float
    risk_fraction: float
    raw_kelly: float
    capped: bool


class KellyPositionSizer:
    """Compute the dollar amount to stake on the next trade."""

    def __init__(
        self,
        kelly_fraction: float = 0.25,
        min_risk: float = 0.005,
        max_risk: float = 0.05,
    ):
        self.kelly_fraction = kelly_fraction
        self.min_risk = min_risk
        self.max_risk = max_risk

    def size(
        self,
        balance: float,
        win_probability: float,
        payout: float,
    ) -> SizingResult:
        p = clamp(float(win_probability), 0.0, 1.0)
        q = 1.0 - p
        b = max(float(payout), 1e-6)

        raw_kelly = (b * p - q) / b
        # Scale by our safety factor
        f = raw_kelly * self.kelly_fraction

        capped = False
        if f <= 0:
            f = 0.0
        if f > self.max_risk:
            f = self.max_risk
            capped = True
        if 0 < f < self.min_risk:
            f = self.min_risk

        amount = max(0.0, balance * f)
        return SizingResult(
            amount=round(amount, 2),
            risk_fraction=f,
            raw_kelly=raw_kelly,
            capped=capped,
        )
