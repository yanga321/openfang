"""Event-driven backtesting engine for Project Omega.

The backtester replays historical candles through the same
:class:`MasterCoordinator` used in production, so any strategy or ensemble
tweak is automatically exercised. It produces a :class:`BacktestReport` with
the performance metrics the architecture doc emphasises:

* Total trades, win rate, cumulative PnL, Sharpe, Sortino
* Maximum drawdown and longest losing streak
* Per-strategy breakdown (when the coordinator reports a strategy tag)

The engine is deliberately I/O-free (no DB writes, no Telegram messages) so
it can run inside ``pytest`` without mocking the whole stack.
"""

from __future__ import annotations

import math
import statistics
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence

from ..agents.coordinator import MasterCoordinator
from ..api.data_providers import Candle, MarketDataProvider
from ..config.constants import Timeframe
from ..utils import get_logger

log = get_logger("backtester")


# ---------------------- Replay data provider ----------------------

class ReplayProvider:
    """Market-data provider that serves candles up to a moving cursor."""

    def __init__(self, candles: Sequence[Candle]):
        self._candles = list(candles)
        self._cursor = 0

    def advance(self) -> None:
        self._cursor += 1

    @property
    def exhausted(self) -> bool:
        return self._cursor >= len(self._candles)

    async def get_candles(self, asset: str, timeframe, count: int = 200):
        end = min(self._cursor + 1, len(self._candles))
        start = max(0, end - count)
        return self._candles[start:end]

    async def get_price(self, asset: str) -> float:
        if self._cursor < len(self._candles):
            return float(self._candles[self._cursor].close)
        return float(self._candles[-1].close)

    async def get_payout(self, asset: str) -> float:
        return 0.8


# ------------------------ Reporting types ------------------------

@dataclass
class BacktestTrade:
    index: int
    asset: str
    direction: str
    amount: float
    entry_price: float
    exit_price: float
    pnl: float
    strategy: Optional[str]
    confidence: float


@dataclass
class BacktestReport:
    trades: List[BacktestTrade] = field(default_factory=list)
    starting_balance: float = 1000.0
    ending_balance: float = 1000.0

    @property
    def n_trades(self) -> int:
        return len(self.trades)

    @property
    def wins(self) -> int:
        return sum(1 for t in self.trades if t.pnl > 0)

    @property
    def losses(self) -> int:
        return sum(1 for t in self.trades if t.pnl < 0)

    @property
    def win_rate(self) -> float:
        return self.wins / self.n_trades if self.n_trades else 0.0

    @property
    def pnl(self) -> float:
        return sum(t.pnl for t in self.trades)

    @property
    def returns(self) -> List[float]:
        return [t.pnl / self.starting_balance for t in self.trades]

    @property
    def sharpe(self) -> float:
        r = self.returns
        if len(r) < 2:
            return 0.0
        mean = statistics.fmean(r)
        stdev = statistics.pstdev(r) or 1e-9
        # Trade-level Sharpe annualised for ~250 trading days, 4 trades/day.
        return mean / stdev * math.sqrt(1000)

    @property
    def sortino(self) -> float:
        r = self.returns
        if len(r) < 2:
            return 0.0
        downside = [x for x in r if x < 0]
        if not downside:
            return float("inf")
        mean = statistics.fmean(r)
        dstd = statistics.pstdev(downside) or 1e-9
        return mean / dstd * math.sqrt(1000)

    @property
    def max_drawdown(self) -> float:
        equity = self.starting_balance
        peak = equity
        max_dd = 0.0
        for t in self.trades:
            equity += t.pnl
            peak = max(peak, equity)
            dd = (peak - equity) / peak if peak > 0 else 0.0
            max_dd = max(max_dd, dd)
        return max_dd

    @property
    def longest_loss_streak(self) -> int:
        longest = 0
        current = 0
        for t in self.trades:
            if t.pnl < 0:
                current += 1
                longest = max(longest, current)
            else:
                current = 0
        return longest

    def by_strategy(self) -> Dict[str, Dict[str, float]]:
        groups: Dict[str, List[BacktestTrade]] = {}
        for t in self.trades:
            key = t.strategy or "UNLABELLED"
            groups.setdefault(key, []).append(t)
        summary = {}
        for strategy, trades in groups.items():
            total = len(trades)
            wins = sum(1 for t in trades if t.pnl > 0)
            pnl = sum(t.pnl for t in trades)
            summary[strategy] = {
                "trades": total,
                "win_rate": wins / total if total else 0.0,
                "pnl": pnl,
            }
        return summary

    def to_dict(self) -> Dict[str, float]:
        return {
            "trades": self.n_trades,
            "wins": self.wins,
            "losses": self.losses,
            "win_rate": round(self.win_rate, 4),
            "pnl": round(self.pnl, 2),
            "starting_balance": self.starting_balance,
            "ending_balance": round(self.ending_balance, 2),
            "sharpe": round(self.sharpe, 4),
            "sortino": round(self.sortino, 4),
            "max_drawdown": round(self.max_drawdown, 4),
            "longest_loss_streak": self.longest_loss_streak,
        }


# --------------------------- Engine ---------------------------

class Backtester:
    """Event-driven backtester that drives a :class:`MasterCoordinator`."""

    def __init__(
        self,
        coordinator_factory,
        *,
        starting_balance: float = 1000.0,
        risk_per_trade: float = 0.02,
        payout: float = 0.8,
        min_confidence: float = 0.6,
    ) -> None:
        self.coordinator_factory = coordinator_factory
        self.starting_balance = float(starting_balance)
        self.risk_per_trade = float(risk_per_trade)
        self.payout = float(payout)
        self.min_confidence = float(min_confidence)

    async def run(
        self,
        asset: str,
        candles: Sequence[Candle],
        *,
        timeframe: Timeframe | str = Timeframe.M1,
        warmup: int = 120,
        step: int = 1,
    ) -> BacktestReport:
        if len(candles) <= warmup + 2:
            raise ValueError(
                f"Need at least warmup+2={warmup + 2} candles; got {len(candles)}."
            )

        provider = ReplayProvider(candles)
        provider._cursor = warmup
        coordinator: MasterCoordinator = self.coordinator_factory(provider)

        report = BacktestReport(starting_balance=self.starting_balance)
        balance = self.starting_balance

        while not provider.exhausted and provider._cursor < len(candles) - 1:
            try:
                signal = await coordinator.generate_signal(
                    asset, timeframe=timeframe, expiry_seconds=60
                )
            except Exception as exc:  # pragma: no cover - defensive
                log.warning("Backtest signal error at {}: {}", provider._cursor, exc)
                provider._cursor += step
                continue

            if signal.direction in ("CALL", "PUT") and signal.confidence >= self.min_confidence:
                amount = balance * self.risk_per_trade
                entry_price = float(candles[provider._cursor].close)
                exit_price = float(candles[provider._cursor + 1].close)
                won = (
                    (signal.direction == "CALL" and exit_price > entry_price)
                    or (signal.direction == "PUT" and exit_price < entry_price)
                )
                pnl = amount * self.payout if won else -amount
                balance += pnl
                report.trades.append(
                    BacktestTrade(
                        index=provider._cursor,
                        asset=asset,
                        direction=signal.direction,
                        amount=amount,
                        entry_price=entry_price,
                        exit_price=exit_price,
                        pnl=round(pnl, 2),
                        strategy=signal.strategy,
                        confidence=float(signal.confidence),
                    )
                )
            provider._cursor += max(1, step)

        report.ending_balance = round(balance, 2)
        return report
