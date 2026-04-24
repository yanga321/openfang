"""Master Coordinator.

Runs the full agent pipeline for a single (asset, timeframe) request:

    1. Fetch candles from the market-data provider.
    2. Pre-compute the indicator bundle once (shared with all agents).
    3. Fan-out agent.analyze() in parallel via asyncio.gather with per-agent
       timeout and metrics instrumentation.
    4. Aggregate votes through the EnsembleAggregator (Bayesian-weighted).
    5. Apply the StrategyRotator to pick an active strategy based on regime.
    6. Optionally enrich confidence with multi-timeframe confluence.
    7. Emit a high-level Signal + ensemble breakdown for downstream use.

The coordinator is intentionally decoupled from the Telegram / execution
layers so it can be unit-tested and reused by backtesters.
"""

from __future__ import annotations

import asyncio
import time
from typing import Dict, Iterable, List, Optional, Sequence

from ..analysis.confluence import compute_confluence
from ..analysis.ensemble import EnsembleAggregator, EnsembleResult
from ..analysis.indicators import IndicatorEngine
from ..analysis.signals import Signal
from ..analysis.strategy_rotator import RegimeFeatures, StrategyRotator
from ..api.data_providers import MarketDataProvider, candles_to_dataframe
from ..config import get_settings
from ..config.constants import MIN_CANDLES_FOR_ANALYSIS, Timeframe
from ..observability import metrics
from ..utils import get_logger
from ..utils.exceptions import AgentError
from .base_agent import AgentContext, BaseAgent
from .harmonic_agent import HarmonicAgent
from .ml_agent import MLAgent
from .pattern_agent import PatternAgent
from .regime_agent import RegimeAgent
from .sentiment_agent import SentimentAgent
from .technical_agent import TechnicalAnalysisAgent

log = get_logger("coordinator")


class MasterCoordinator:
    """Run the full multi-agent pipeline for a given asset/timeframe."""

    def __init__(
        self,
        market_data: MarketDataProvider,
        agents: Optional[List[BaseAgent]] = None,
        ensemble: Optional[EnsembleAggregator] = None,
        *,
        candle_count: int = 200,
        agent_timeout_seconds: float = 5.0,
        strategy_rotator: Optional[StrategyRotator] = None,
        higher_timeframes: Optional[Sequence[Timeframe]] = None,
    ):
        self.settings = get_settings()
        self.market_data = market_data
        self.candle_count = int(candle_count)
        self.agent_timeout_seconds = float(agent_timeout_seconds)

        self.agents: List[BaseAgent] = agents or [
            TechnicalAnalysisAgent(),
            MLAgent(),
            PatternAgent(),
            HarmonicAgent(),
            RegimeAgent(),
            SentimentAgent(),
        ]
        self.ensemble = ensemble or EnsembleAggregator()
        self.indicator_engine = IndicatorEngine()
        self.strategy_rotator = strategy_rotator or StrategyRotator()
        self.higher_timeframes: List[Timeframe] = list(
            higher_timeframes or [Timeframe.M5, Timeframe.M15]
        )

    # --------------------- Public entrypoint -----------------------

    async def generate_signal(
        self,
        asset: str,
        timeframe: Timeframe | str = Timeframe.M1,
        expiry_seconds: int = 300,
    ) -> Signal:
        tf_str = timeframe.value if isinstance(timeframe, Timeframe) else timeframe
        metrics.record_signal(asset)

        candles = await self.market_data.get_candles(
            asset, timeframe, count=self.candle_count
        )
        df = candles_to_dataframe(candles)
        if len(df) < MIN_CANDLES_FOR_ANALYSIS:
            return Signal(
                asset=asset,
                timeframe=tf_str,
                direction="HOLD",
                confidence=0.0,
                expiry_seconds=expiry_seconds,
                reasoning=(
                    f"Only {len(df)} candles available; "
                    f"need {MIN_CANDLES_FOR_ANALYSIS}."
                ),
            )

        bundle = self.indicator_engine.compute(df)
        ctx = AgentContext(
            asset=asset,
            timeframe=tf_str,
            candles=df,
            indicator_bundle=bundle,
            price=float(df["close"].iloc[-1]),
        )

        clean_votes = await self._run_agents(ctx)
        result: EnsembleResult = self.ensemble.aggregate(clean_votes)

        decision = self._select_strategy(ctx, bundle)

        # Apply strategy-specific per-agent weight biases (non-persistent).
        if decision.agent_weight_bias:
            self._apply_temporary_weight_bias(decision.agent_weight_bias)
            result = self.ensemble.aggregate(clean_votes)

        # Multi-timeframe confluence enrichment
        confluence = await self._compute_confluence(asset, result.direction)
        confidence = float(result.confidence)
        if confluence is not None and result.direction in ("CALL", "PUT"):
            # Blend ensemble confidence with HTF confluence (70/30).
            confidence = max(0.0, min(1.0, 0.7 * confidence + 0.3 * confluence.score))

        signal = Signal(
            asset=asset,
            timeframe=tf_str,
            direction=result.direction,
            confidence=round(confidence, 4),
            expiry_seconds=expiry_seconds,
            regime=ctx.regime,
            strategy=decision.strategy,
            price_at_signal=ctx.price,
            votes=result.votes,
            reasoning=(
                f"{result.reasoning} Strategy={decision.strategy} "
                f"({decision.reasoning})"
                + (
                    f" Confluence={confluence.score:.2f} "
                    f"({confluence.aligned_timeframes}/{confluence.total_timeframes} TF)."
                    if confluence is not None else ""
                )
            ),
        )
        log.info(
            "Signal {} {} -> {} conf={:.2f} agree={:.2f} regime={} strategy={}",
            asset,
            tf_str,
            result.direction,
            confidence,
            result.agreement,
            ctx.regime,
            decision.strategy,
        )
        return signal

    # ------------------- Agent execution ---------------------------

    async def _run_agents(self, ctx: AgentContext) -> List:
        active = [a for a in self.agents if a.enabled]
        tasks = [
            self._analyze_with_timeout(agent, ctx) for agent in active
        ]
        votes = await asyncio.gather(*tasks, return_exceptions=True)
        clean: List = []
        for agent, v in zip(active, votes):
            if isinstance(v, Exception):
                log.warning("Agent {} raised: {}", agent.name, v)
                continue
            clean.append(v)
        return clean

    async def _analyze_with_timeout(self, agent: BaseAgent, ctx: AgentContext):
        start = time.monotonic()
        try:
            return await asyncio.wait_for(
                agent.analyze(ctx), timeout=self.agent_timeout_seconds
            )
        except asyncio.TimeoutError as exc:
            raise AgentError(
                f"Agent {agent.name} exceeded {self.agent_timeout_seconds}s timeout"
            ) from exc
        finally:
            metrics.record_agent_latency(agent.name, time.monotonic() - start)

    # ---------------------- Strategy rotation ----------------------

    def _select_strategy(self, ctx: AgentContext, bundle):
        features = RegimeFeatures(
            hurst=getattr(bundle, "hurst", 0.5),
            adx=getattr(bundle, "adx", 15.0),
            atr_ratio=max(0.0, getattr(bundle, "atr", 0.0) / max(ctx.price, 1e-9)),
            bb_width_ratio=max(
                0.0,
                (getattr(bundle, "bb_upper", 0.0) - getattr(bundle, "bb_lower", 0.0))
                / max(ctx.price, 1e-9),
            ),
            rsi=getattr(bundle, "rsi", 50.0),
        )
        return self.strategy_rotator.decide(features)

    # ----------------- Multi-timeframe confluence ------------------

    async def _compute_confluence(
        self, asset: str, direction: str
    ) -> Optional[object]:
        if direction not in ("CALL", "PUT"):
            return None
        if not self.higher_timeframes:
            return None
        try:
            fetches = await asyncio.gather(
                *(
                    self.market_data.get_candles(asset, tf, count=max(60, self.candle_count // 3))
                    for tf in self.higher_timeframes
                ),
                return_exceptions=True,
            )
        except Exception as exc:  # pragma: no cover - defensive
            log.debug("Confluence fetch failed: {}", exc)
            return None

        tf_to_candles = {}
        for tf, candles in zip(self.higher_timeframes, fetches):
            if isinstance(candles, Exception):
                continue
            tf_to_candles[tf.value if isinstance(tf, Timeframe) else str(tf)] = candles
        if not tf_to_candles:
            return None
        return compute_confluence(direction, tf_to_candles)

    # ------------------- Agent weight adjustment -------------------

    def update_weight(self, agent_name: str, new_weight: float) -> None:
        self.ensemble.set_weight(agent_name, new_weight)

    def _apply_temporary_weight_bias(self, bias: Dict[str, float]) -> None:
        for agent_name, multiplier in bias.items():
            current = self.ensemble.weights.get(agent_name, 1.0)
            self.ensemble.set_weight(agent_name, current * float(multiplier))
        self.ensemble.normalize()

    def record_trade_outcome(
        self, agents: Iterable[str], won: bool
    ) -> None:
        """Feed resolved trade outcomes back into the Bayesian ensemble."""
        for agent in agents:
            self.ensemble.update_outcome(agent, won)
