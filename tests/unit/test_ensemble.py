"""Unit tests for the Bayesian ensemble aggregator."""

from __future__ import annotations

from src.analysis.ensemble import AgentPosterior, EnsembleAggregator
from src.analysis.signals import SignalVote


def _vote(agent: str, direction: str, conf: float) -> SignalVote:
    return SignalVote(agent=agent, direction=direction, confidence=conf, reasoning="x")


def test_unanimous_call_produces_call():
    ens = EnsembleAggregator({"a": 1.0, "b": 1.0, "c": 1.0})
    votes = [_vote("a", "CALL", 0.9), _vote("b", "CALL", 0.8), _vote("c", "CALL", 0.7)]
    result = ens.aggregate(votes)
    assert result.direction == "CALL"
    assert result.confidence > 0.3
    assert result.agreement == 1.0


def test_split_votes_degrade_confidence():
    ens = EnsembleAggregator({"a": 1.0, "b": 1.0})
    votes = [_vote("a", "CALL", 0.9), _vote("b", "PUT", 0.9)]
    result = ens.aggregate(votes)
    assert result.direction in ("CALL", "PUT", "HOLD")
    assert result.confidence <= 0.5


def test_hold_veto():
    ens = EnsembleAggregator({"a": 1.0, "b": 1.0, "c": 1.0})
    votes = [_vote("a", "HOLD", 1.0), _vote("b", "HOLD", 1.0), _vote("c", "CALL", 0.9)]
    result = ens.aggregate(votes)
    assert result.direction == "HOLD"


def test_empty_votes():
    ens = EnsembleAggregator()
    assert ens.aggregate([]).direction == "HOLD"


def test_posterior_update_changes_effective_weight():
    ens = EnsembleAggregator({"good": 1.0, "bad": 1.0})
    # 'good' wins 8/10, 'bad' wins 2/10
    for _ in range(8):
        ens.update_outcome("good", True)
        ens.update_outcome("bad", False)
    for _ in range(2):
        ens.update_outcome("good", False)
        ens.update_outcome("bad", True)
    eff_good = ens.effective_weight("good")
    eff_bad = ens.effective_weight("bad")
    assert eff_good > eff_bad


def test_posterior_mean_bounds():
    p = AgentPosterior()
    assert 0.0 < p.mean < 1.0
    p.update(True)
    assert p.mean > 0.5
