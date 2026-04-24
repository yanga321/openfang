"""Integration tests for the local MARL trainer."""

from __future__ import annotations

from src.agents.marl import TradingSwarmEnv, train_locally, train_with_rllib


def test_swarm_env_reset_step(make_candles):
    candles = make_candles(200, seed=5)
    env = TradingSwarmEnv(candles, agents=["a", "b"], window=100)
    obs = env.reset()
    assert set(obs.keys()) == {"a", "b"}
    result = env.step({"a": (1, 0.8), "b": (2, 0.6)})
    assert not result.done
    assert set(result.rewards.keys()) == {"a", "b"}


def test_train_locally_returns_normalised_weights(make_candles):
    candles = make_candles(400, seed=9)
    weights = train_locally(candles, ["momentum_agent", "reversion_agent"], episodes=1)
    assert set(weights.keys()) == {"momentum_agent", "reversion_agent"}
    assert abs(sum(weights.values()) - 1.0) < 1e-6


def test_train_with_rllib_falls_back_gracefully(make_candles):
    candles = make_candles(400, seed=3)
    weights = train_with_rllib(candles, ["a", "b"], episodes=1)
    assert set(weights.keys()) == {"a", "b"}
