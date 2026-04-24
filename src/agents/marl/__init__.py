"""Multi-agent reinforcement learning (MARL) subsystem.

The full production implementation targets Ray RLlib with a custom
``TradingSwarmEnv``; in this scaffold we ship a lightweight, pure-Python
trainer that:

* Defines the same observation/action contract as the Ray version.
* Plays back historical candles, letting each agent produce a directional
  vote with confidence.
* Updates per-agent Beta posteriors and returns Sharpe-style weights that
  can be pushed back into :class:`src.analysis.ensemble.EnsembleAggregator`.

When Ray is installed, :func:`train_with_rllib` kicks off the full PPO-based
training loop described in the architecture doc; otherwise callers fall back
to :func:`train_locally` which is deterministic and CI-friendly.
"""

from .swarm_env import TradingSwarmEnv  # noqa: F401
from .trainer import train_locally, train_with_rllib  # noqa: F401
