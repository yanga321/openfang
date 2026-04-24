"""Performance analytics — win-rate, Sharpe, drawdown etc."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable, List


@dataclass
class PerformanceReport:
    count: int
    wins: int
    losses: int
    win_rate: float
    total_pnl: float
    avg_pnl: float
    max_drawdown: float
    sharpe: float

    def to_dict(self) -> dict:
        return self.__dict__


class PerformanceAnalytics:
    @staticmethod
    def compute(pnls: Iterable[float]) -> PerformanceReport:
        values: List[float] = list(pnls)
        n = len(values)
        if n == 0:
            return PerformanceReport(0, 0, 0, 0.0, 0.0, 0.0, 0.0, 0.0)
        wins = sum(1 for v in values if v > 0)
        losses = sum(1 for v in values if v < 0)
        total = sum(values)
        avg = total / n

        # Max drawdown on equity curve
        peak = 0.0
        equity = 0.0
        max_dd = 0.0
        for v in values:
            equity += v
            if equity > peak:
                peak = equity
            dd = peak - equity
            if dd > max_dd:
                max_dd = dd

        # Sharpe — treat each trade as a period
        if n > 1:
            mean = avg
            var = sum((v - mean) ** 2 for v in values) / (n - 1)
            std = math.sqrt(var)
            sharpe = (mean / std) * math.sqrt(n) if std > 0 else 0.0
        else:
            sharpe = 0.0

        return PerformanceReport(
            count=n,
            wins=wins,
            losses=losses,
            win_rate=wins / max(1, wins + losses),
            total_pnl=round(total, 2),
            avg_pnl=round(avg, 2),
            max_drawdown=round(max_dd, 2),
            sharpe=round(sharpe, 3),
        )
