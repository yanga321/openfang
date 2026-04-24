"""Lightweight multi-agent trading environment.

This is intentionally *not* a Ray-dependent implementation; it mirrors the
observation/action contract of the Ray RLlib variant described in the
architecture doc so the same agents can be plugged in either runtime.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Sequence, Tuple

from ...api.data_providers import Candle


@dataclass
class SwarmStepResult:
    observations: Dict[str, List[float]]
    rewards: Dict[str, float]
    done: bool
    info: Dict[str, Dict[str, float]] = field(default_factory=dict)


class TradingSwarmEnv:
    """Replay-based multi-agent trading environment.

    Parameters
    ----------
    candles:
        Historical candles to replay. Must have at least ``window + 2`` bars.
    agents:
        List of agent IDs participating in the swarm.
    window:
        Number of recent bars included in each observation.
    """

    def __init__(
        self,
        candles: Sequence[Candle],
        agents: Sequence[str],
        *,
        window: int = 100,
        payout: float = 0.8,
    ) -> None:
        if len(candles) < window + 2:
            raise ValueError(f"Need at least {window + 2} candles, got {len(candles)}.")
        self.candles = list(candles)
        self.agents = list(agents)
        self.window = int(window)
        self.payout = float(payout)
        self._cursor = self.window

    # ---------------- protocol ----------------

    def reset(self) -> Dict[str, List[float]]:
        self._cursor = self.window
        return self._observations()

    def step(self, actions: Dict[str, Tuple[int, float]]) -> SwarmStepResult:
        """Advance one step; ``actions[agent] = (direction, confidence)``.

        ``direction`` is 0=HOLD, 1=CALL, 2=PUT.
        """
        if self._cursor >= len(self.candles) - 1:
            return SwarmStepResult({}, {}, done=True)

        current = self.candles[self._cursor]
        nxt = self.candles[self._cursor + 1]
        price_move = nxt.close - current.close

        rewards: Dict[str, float] = {}
        info: Dict[str, Dict[str, float]] = {}
        for agent in self.agents:
            direction, confidence = actions.get(agent, (0, 0.0))
            if direction == 0:
                reward = -0.01  # small penalty for indecision
            elif direction == 1:  # CALL
                reward = self.payout * confidence if price_move > 0 else -confidence
            else:  # PUT
                reward = self.payout * confidence if price_move < 0 else -confidence
            rewards[agent] = float(reward)
            info[agent] = {"price_move": price_move, "confidence": float(confidence)}

        self._cursor += 1
        done = self._cursor >= len(self.candles) - 1
        return SwarmStepResult(
            observations=self._observations(),
            rewards=rewards,
            done=done,
            info=info,
        )

    # ---------------- helpers ----------------

    def _observations(self) -> Dict[str, List[float]]:
        start = self._cursor - self.window
        window_candles = self.candles[start:self._cursor]
        base = window_candles[0].close or 1.0
        obs = []
        for c in window_candles:
            obs.extend([
                (c.open - base) / base,
                (c.high - base) / base,
                (c.low - base) / base,
                (c.close - base) / base,
            ])
        return {agent: list(obs) for agent in self.agents}
