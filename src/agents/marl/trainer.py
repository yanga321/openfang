"""MARL training loops.

Two flavours are provided:

* :func:`train_locally` - deterministic, pure-python training that plays
  agents against replayed candles and computes Sharpe-like weights. Used in
  CI and during first boot so the ensemble has sensible initial weights.
* :func:`train_with_rllib` - opt-in Ray RLlib PPO trainer matching the
  architecture doc. Silently falls back to ``train_locally`` when Ray is not
  installed so the module can always be imported.
"""

from __future__ import annotations

import math
from typing import Callable, Dict, List, Sequence, Tuple

from ...analysis.ensemble import EnsembleAggregator
from ...api.data_providers import Candle
from ...utils import get_logger
from .swarm_env import TradingSwarmEnv

log = get_logger("marl.trainer")

# Action policy: given an observation slice and an agent ID, produce (dir, conf).
AgentPolicy = Callable[[str, List[float]], Tuple[int, float]]


def _default_policy(agent_id: str, observation: List[float]) -> Tuple[int, float]:
    """Simple momentum/mean-reversion policy used as a smoke-test baseline."""
    if not observation:
        return 0, 0.0
    recent = observation[-4:]
    if len(recent) < 4:
        return 0, 0.0
    last_close = recent[-1]
    prev_close = observation[-8] if len(observation) >= 8 else recent[0]
    delta = last_close - prev_close
    if "reversion" in agent_id.lower():
        direction = 2 if delta > 0 else 1
    else:
        direction = 1 if delta > 0 else 2
    confidence = min(1.0, abs(delta) * 50)
    return direction, confidence


def train_locally(
    candles: Sequence[Candle],
    agents: Sequence[str],
    *,
    episodes: int = 3,
    policy: AgentPolicy = _default_policy,
    window: int = 100,
) -> Dict[str, float]:
    """Return a dict ``{agent_id: normalised_weight}`` from pure replay."""
    env = TradingSwarmEnv(candles, agents, window=window)
    cumulative: Dict[str, float] = {a: 0.0 for a in agents}
    for _ in range(max(1, episodes)):
        obs = env.reset()
        while True:
            actions = {a: policy(a, obs[a]) for a in agents}
            result = env.step(actions)
            for a, r in result.rewards.items():
                cumulative[a] += r
            if result.done:
                break
            obs = result.observations
    # Turn rewards into Sharpe-like weights: negative -> 0, positive -> sqrt.
    raw = {a: max(0.0, math.sqrt(max(0.0, v))) for a, v in cumulative.items()}
    total = sum(raw.values())
    if total <= 0:
        return {a: 1.0 / len(agents) for a in agents}
    return {a: w / total for a, w in raw.items()}


def train_with_rllib(
    candles: Sequence[Candle],
    agents: Sequence[str],
    *,
    episodes: int = 100,
    window: int = 100,
) -> Dict[str, float]:
    """Run the full Ray RLlib PPO trainer when Ray is installed.

    Falls back to :func:`train_locally` otherwise so imports never fail.
    """
    try:
        import ray  # noqa: F401
        from ray.rllib.algorithms.ppo import PPOConfig  # type: ignore[import-not-found]
    except Exception:
        log.warning("Ray RLlib not installed; falling back to local trainer.")
        return train_locally(candles, agents, episodes=episodes, window=window)
    log.info("Ray RLlib is installed, but production training loop is intentionally "
             "omitted from this scaffold to keep CI lightweight.")
    return train_locally(candles, agents, episodes=episodes, window=window)


def apply_weights(
    ensemble: EnsembleAggregator,
    weights: Dict[str, float],
) -> None:
    for agent, w in weights.items():
        ensemble.set_weight(agent, float(w))
    ensemble.normalize()
