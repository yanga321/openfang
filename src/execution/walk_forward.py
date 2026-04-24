"""Walk-forward evaluation helper.

Splits a long historical candle series into rolling ``(train, test)`` windows
and runs a :class:`Backtester` over each test window. This mimics the
architecture doc's "paper trading over expanding window" requirement and is
the gold-standard way to stress-test a binary options strategy for regime
robustness.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Dict, List, Sequence

from ..api.data_providers import Candle
from .backtester import BacktestReport, Backtester


@dataclass
class WalkForwardWindow:
    train_start: int
    train_end: int
    test_start: int
    test_end: int
    report: BacktestReport


@dataclass
class WalkForwardResult:
    windows: List[WalkForwardWindow] = field(default_factory=list)

    def aggregate(self) -> Dict[str, float]:
        total_trades = sum(w.report.n_trades for w in self.windows)
        wins = sum(w.report.wins for w in self.windows)
        pnl = sum(w.report.pnl for w in self.windows)
        win_rate = wins / total_trades if total_trades else 0.0
        sharpes = [w.report.sharpe for w in self.windows if w.report.n_trades]
        mean_sharpe = sum(sharpes) / len(sharpes) if sharpes else 0.0
        max_dd = max((w.report.max_drawdown for w in self.windows), default=0.0)
        return {
            "windows": len(self.windows),
            "trades": total_trades,
            "win_rate": round(win_rate, 4),
            "pnl": round(pnl, 2),
            "mean_sharpe": round(mean_sharpe, 4),
            "max_drawdown": round(max_dd, 4),
        }


async def walk_forward(
    backtester_factory: Callable[[], Backtester],
    candles: Sequence[Candle],
    asset: str,
    *,
    train_size: int = 2000,
    test_size: int = 500,
    step: int = 500,
    warmup: int = 120,
) -> WalkForwardResult:
    result = WalkForwardResult()
    n = len(candles)
    start = 0
    while start + train_size + test_size <= n:
        train_end = start + train_size
        test_end = train_end + test_size
        test_window = list(candles[start:test_end])
        bt = backtester_factory()
        report = await bt.run(
            asset=asset,
            candles=test_window,
            warmup=min(warmup, train_size - 1),
        )
        result.windows.append(
            WalkForwardWindow(
                train_start=start,
                train_end=train_end,
                test_start=train_end,
                test_end=test_end,
                report=report,
            )
        )
        start += step
    return result
