"""Integration test: run the full coordinator through the backtester.

We use a short synthetic candle stream so the test stays fast, and verify
that the backtester produces a valid :class:`BacktestReport` with non-trivial
telemetry.
"""

from __future__ import annotations

import pytest

from src.agents.coordinator import MasterCoordinator
from src.analysis.ensemble import EnsembleAggregator
from src.config.constants import Timeframe
from src.execution.backtester import Backtester


@pytest.mark.asyncio
async def test_backtester_runs_and_reports(make_candles):
    candles = make_candles(400, seed=11)

    def factory(provider):
        return MasterCoordinator(
            market_data=provider,
            ensemble=EnsembleAggregator(),
            candle_count=150,
            higher_timeframes=[],  # keep it fast
        )

    bt = Backtester(coordinator_factory=factory, min_confidence=0.1)
    report = await bt.run(
        asset="EURUSD_otc",
        candles=candles,
        timeframe=Timeframe.M1,
        warmup=150,
        step=5,
    )
    payload = report.to_dict()
    assert payload["trades"] >= 0
    assert payload["starting_balance"] == 1000.0
    assert "sharpe" in payload
    assert "max_drawdown" in payload
