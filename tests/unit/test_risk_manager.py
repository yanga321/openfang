"""Unit tests for the risk manager and circuit breakers."""

from __future__ import annotations

from src.risk.limits import RiskLimits
from src.risk.manager import RiskManager


def _mgr() -> RiskManager:
    return RiskManager(
        limits=RiskLimits(
            max_risk_per_trade=0.05,
            daily_loss_limit=0.1,
            max_drawdown=0.2,
            max_consecutive_losses=3,
            cooldown_minutes=1,
            min_payout=0.7,
            min_confidence=0.6,
        )
    )


def test_low_confidence_blocks_trade():
    mgr = _mgr()
    d = mgr.evaluate(1, confidence=0.3, payout=0.8, balance=1000)
    assert not d.allowed
    assert "confidence" in d.reason.lower()


def test_low_payout_blocks_trade():
    mgr = _mgr()
    d = mgr.evaluate(1, confidence=0.9, payout=0.5, balance=1000)
    assert not d.allowed
    assert "payout" in d.reason.lower()


def test_valid_signal_sizes_positive():
    mgr = _mgr()
    d = mgr.evaluate(1, confidence=0.85, payout=0.85, balance=1000)
    assert d.allowed
    assert d.suggested_amount > 0
    assert 0 < d.risk_fraction <= 0.05


def test_consecutive_losses_trigger_cooldown():
    mgr = _mgr()
    for _ in range(3):
        mgr.on_trade_result(1, pnl=-10, balance=990)
    d = mgr.evaluate(1, confidence=0.9, payout=0.85, balance=990)
    assert not d.allowed
    assert "cooldown" in d.reason.lower() or "loss" in d.reason.lower()


def test_daily_loss_halt():
    mgr = _mgr()
    # Simulate a -15% drop on day-one starting equity 1000.
    mgr.on_trade_result(1, pnl=-150, balance=850)
    d = mgr.evaluate(1, confidence=0.9, payout=0.85, balance=850)
    assert not d.allowed
    assert "daily" in d.reason.lower() or "drawdown" in d.reason.lower()
