"""Ensemble aggregator with Bayesian dynamic agent weighting.

Upgrades over the v1 weighted-voting aggregator:

* Each agent now owns a Beta(α, β) posterior over its directional accuracy.
  We update it online with :meth:`update_outcome` after each resolved trade,
  so weights converge to Sharpe-like posterior means instead of requiring
  manual tuning.
* An explicit :attr:`consensus_threshold` (default from
  :data:`CONSENSUS_THRESHOLD`) gates the final direction and confidence
  scaling, matching the behaviour promised in the architecture doc.
* The :class:`EnsembleResult` payload now contains ``posterior``
  information so the Telegram layer and metrics can surface it.
* Backwards compatible: legacy callers constructing
  ``EnsembleAggregator(weights=...)`` still work.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from ..config.constants import CONSENSUS_THRESHOLD, DEFAULT_AGENT_WEIGHTS
from ..utils import get_logger
from .signals import SignalVote

log = get_logger("ensemble")


# ------------------------ Data structures ------------------------

@dataclass
class AgentPosterior:
    """Beta(α, β) posterior over an agent's directional accuracy."""

    alpha: float = 2.0  # prior successes
    beta: float = 2.0   # prior failures
    last_loss_streak: int = 0

    @property
    def mean(self) -> float:
        return self.alpha / (self.alpha + self.beta)

    @property
    def sharpe_like(self) -> float:
        # Re-scale posterior mean to emphasise confident agents:
        # [0.5 -> 0, 1.0 -> 1]. Agents below 50% get close-to-zero weight.
        return max(0.0, (self.mean - 0.5) * 2.0)

    def update(self, won: bool, decay: float = 0.98) -> None:
        # Exponential forgetting keeps weights responsive to regime shifts.
        self.alpha *= decay
        self.beta *= decay
        if won:
            self.alpha += 1.0
            self.last_loss_streak = 0
        else:
            self.beta += 1.0
            self.last_loss_streak += 1


@dataclass
class EnsembleResult:
    direction: str            # CALL / PUT / HOLD
    confidence: float         # 0..1 weighted consensus
    agreement: float          # share of weight agreeing with direction
    votes: List[SignalVote]
    breakdown: Dict[str, Dict[str, float]]
    reasoning: str
    posteriors: Dict[str, float] = field(default_factory=dict)


# ------------------------ Aggregator ------------------------

class EnsembleAggregator:
    """Weighted voting + online Bayesian weight adaptation.

    The aggregator keeps two separate weight dictionaries:

    * ``self.weights``        - static prior weights (from config or plan).
    * ``self._posteriors``    - learned Beta posteriors per agent.

    The effective weight for an agent is
    ``weights[agent] * (0.5 + posterior.sharpe_like)`` so prior information
    still matters at cold start while outperforming agents get rewarded over
    time.
    """

    def __init__(
        self,
        weights: Optional[Dict[str, float]] = None,
        *,
        consensus_threshold: float = CONSENSUS_THRESHOLD,
    ):
        self.weights: Dict[str, float] = dict(weights or DEFAULT_AGENT_WEIGHTS)
        self.consensus_threshold = float(consensus_threshold)
        self._posteriors: Dict[str, AgentPosterior] = {
            agent: AgentPosterior() for agent in self.weights
        }

    # --------------------- Weight management -----------------------

    def set_weight(self, agent: str, weight: float) -> None:
        self.weights[agent] = max(0.0, float(weight))
        self._posteriors.setdefault(agent, AgentPosterior())

    def normalize(self) -> None:
        total = sum(self.weights.values())
        if total <= 0:
            return
        for k in self.weights:
            self.weights[k] /= total

    def effective_weight(self, agent: str) -> float:
        base = self.weights.get(agent, 0.1)
        posterior = self._posteriors.setdefault(agent, AgentPosterior())
        return max(0.0, base * (0.5 + posterior.sharpe_like))

    def update_outcome(self, agent: str, won: bool) -> None:
        """Call after each resolved trade to adapt the agent's weight."""
        if not agent:
            return
        post = self._posteriors.setdefault(agent, AgentPosterior())
        post.update(won)

    def snapshot_posteriors(self) -> Dict[str, float]:
        return {a: round(p.mean, 4) for a, p in self._posteriors.items()}

    # ------------------------ Aggregation --------------------------

    def aggregate(self, votes: List[SignalVote]) -> EnsembleResult:
        if not votes:
            return EnsembleResult(
                direction="HOLD",
                confidence=0.0,
                agreement=0.0,
                votes=[],
                breakdown={},
                reasoning="No agent votes available.",
                posteriors=self.snapshot_posteriors(),
            )

        scores: Dict[str, float] = {"CALL": 0.0, "PUT": 0.0, "HOLD": 0.0}
        total_weight = 0.0
        breakdown: Dict[str, Dict[str, float]] = {}

        for v in votes:
            w = self.effective_weight(v.agent)
            total_weight += w
            contribution = w * v.confidence
            scores[v.direction] = scores.get(v.direction, 0.0) + contribution
            breakdown[v.agent] = {
                "direction": (
                    1.0 if v.direction == "CALL"
                    else -1.0 if v.direction == "PUT"
                    else 0.0
                ),
                "confidence": round(v.confidence, 4),
                "weight": round(w, 4),
                "contribution": round(contribution, 4),
                "posterior_mean": round(self._posteriors[v.agent].mean, 4)
                if v.agent in self._posteriors else 0.5,
            }

        if total_weight <= 0:
            total_weight = 1.0

        call = scores["CALL"]
        put = scores["PUT"]
        hold = scores["HOLD"]

        if call == 0 and put == 0:
            return EnsembleResult(
                direction="HOLD",
                confidence=0.0,
                agreement=hold / total_weight if total_weight else 0.0,
                votes=votes,
                breakdown=breakdown,
                reasoning="All agents voted HOLD or produced zero confidence.",
                posteriors=self.snapshot_posteriors(),
            )

        if call >= put:
            direction = "CALL"
            winning, losing = call, put
        else:
            direction = "PUT"
            winning, losing = put, call

        directional_weight = call + put
        agreement = winning / directional_weight if directional_weight else 0.0

        confidence = (winning - losing) / total_weight
        confidence = max(0.0, min(1.0, confidence))

        # HOLD veto: if >=50% weight said HOLD, downgrade.
        if hold >= 0.5 * total_weight:
            direction = "HOLD"
            confidence *= 0.5

        # Entropy penalty: disagreement reduces confidence smoothly.
        entropy_penalty = self._entropy(scores, total_weight)
        confidence *= (1.0 - 0.5 * entropy_penalty)

        # Consensus threshold: if agreement is weak, flip to HOLD.
        if agreement < self.consensus_threshold:
            direction = "HOLD" if confidence < 0.5 else direction
            confidence *= agreement

        confidence = max(0.0, min(1.0, confidence))

        reasoning = self._reasoning(direction, confidence, agreement, votes)
        log.debug(
            "Ensemble -> {} conf={:.2f} agree={:.2f}", direction, confidence, agreement
        )
        return EnsembleResult(
            direction=direction,
            confidence=round(confidence, 4),
            agreement=round(agreement, 4),
            votes=votes,
            breakdown=breakdown,
            reasoning=reasoning,
            posteriors=self.snapshot_posteriors(),
        )

    # ------------------------ Internal utils -----------------------

    @staticmethod
    def _entropy(scores: Dict[str, float], total: float) -> float:
        if total <= 0:
            return 0.0
        probs = [s / total for s in scores.values() if s > 0]
        if not probs:
            return 0.0
        H = -sum(p * math.log(p + 1e-12) for p in probs)
        # Normalise by log(3) since there are three possible directions.
        return min(1.0, H / math.log(3))

    def _reasoning(
        self,
        direction: str,
        confidence: float,
        agreement: float,
        votes: List[SignalVote],
    ) -> str:
        agreeing = [v for v in votes if v.direction == direction]
        names = ", ".join(sorted({v.agent for v in agreeing})) or "none"
        return (
            f"Consensus={direction} confidence={confidence:.2%} "
            f"agreement={agreement:.2%} "
            f"({len(agreeing)}/{len(votes)} agents agree: {names})."
        )
