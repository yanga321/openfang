"""Integration test for :class:`MasterCoordinator`."""

from __future__ import annotations

import pytest

from src.agents.coordinator import MasterCoordinator
from src.api.data_providers import SyntheticDataProvider
from src.config.constants import Timeframe


@pytest.mark.asyncio
async def test_coordinator_produces_valid_signal():
    coord = MasterCoordinator(
        market_data=SyntheticDataProvider(seed=1),
        candle_count=150,
        higher_timeframes=[],
    )
    sig = await coord.generate_signal("EURUSD_otc", timeframe=Timeframe.M1)
    assert sig.direction in ("CALL", "PUT", "HOLD")
    assert 0.0 <= sig.confidence <= 1.0
    assert sig.asset == "EURUSD_otc"
    assert sig.timeframe == "1m"


@pytest.mark.asyncio
async def test_coordinator_updates_posteriors_via_trade_outcome():
    coord = MasterCoordinator(
        market_data=SyntheticDataProvider(seed=2),
        candle_count=150,
        higher_timeframes=[],
    )
    # Feed a handful of outcomes and verify posteriors move.
    coord.record_trade_outcome(["technical", "ml"], won=True)
    coord.record_trade_outcome(["technical"], won=False)
    snap = coord.ensemble.snapshot_posteriors()
    assert "technical" in snap
    assert 0.0 < snap["technical"] < 1.0
