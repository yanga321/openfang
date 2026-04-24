"""Unit tests for strategy rotation, confluence, and typed exceptions."""

from __future__ import annotations

from src.analysis.confluence import classify_trend, compute_confluence
from src.analysis.strategy_rotator import RegimeFeatures, StrategyRotator
from src.utils.exceptions import OmegaError, RiskViolationError


def test_strategy_rotator_momentum():
    sr = StrategyRotator()
    decision = sr.decide(RegimeFeatures(hurst=0.7, adx=30, atr_ratio=0.002, bb_width_ratio=0.01, rsi=60))
    assert decision.strategy == "MOMENTUM"


def test_strategy_rotator_mean_reversion():
    sr = StrategyRotator()
    decision = sr.decide(RegimeFeatures(hurst=0.3, adx=15, atr_ratio=0.001, bb_width_ratio=0.005, rsi=50))
    assert decision.strategy == "MEAN_REVERSION"


def test_strategy_rotator_breakout():
    sr = StrategyRotator()
    decision = sr.decide(RegimeFeatures(hurst=0.5, adx=20, atr_ratio=0.01, bb_width_ratio=0.03, rsi=55))
    assert decision.strategy == "BREAKOUT"


def test_strategy_rotator_range():
    sr = StrategyRotator()
    decision = sr.decide(RegimeFeatures(hurst=0.5, adx=10, atr_ratio=0.001, bb_width_ratio=0.005, rsi=50))
    assert decision.strategy == "RANGE_TRADING"


def test_classify_trend_uptrend(make_candles):
    candles = make_candles(120, drift=0.0005, vol=0.0001, seed=1)
    assert classify_trend(candles) == "UP"


def test_classify_trend_downtrend(make_candles):
    candles = make_candles(120, drift=-0.0005, vol=0.0001, seed=1)
    assert classify_trend(candles) == "DOWN"


def test_confluence_full_alignment(make_candles):
    up = make_candles(120, drift=0.0005, vol=0.0001, seed=2)
    tf_map = {"M5": up, "M15": up, "H1": up}
    result = compute_confluence("CALL", tf_map)
    assert result.score == 1.0


def test_confluence_opposing(make_candles):
    up = make_candles(120, drift=0.0005, vol=0.0001, seed=2)
    down = make_candles(120, drift=-0.0005, vol=0.0001, seed=3)
    tf_map = {"M5": up, "M15": down}
    result = compute_confluence("CALL", tf_map)
    assert 0.0 <= result.score < 1.0


def test_typed_exception_serialises():
    err = RiskViolationError("blocked", context={"reason": "cap"})
    payload = err.to_dict()
    assert payload["code"] == "RiskViolationError"
    assert payload["context"] == {"reason": "cap"}
    assert isinstance(err, OmegaError)
