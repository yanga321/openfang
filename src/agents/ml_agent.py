"""Machine-learning agent.

Feature pipeline + lightweight gradient-boosting classifier that
predicts the probability of the next candle closing higher. The agent
trains itself the first time it is invoked on a given asset using the
history available in the context; the model is cached in-memory.

The spec calls for a full LSTM / Temporal Fusion Transformer stack —
heavy deps are imported lazily in `src/ml/models/` for users who
install `requirements-ml.txt`. This agent is the CPU-only baseline
that works out of the box.
"""

from __future__ import annotations

from typing import Dict, Optional

import numpy as np
import pandas as pd

from ..analysis.signals import SignalVote
from .base_agent import AgentContext, BaseAgent

try:
    from sklearn.ensemble import GradientBoostingClassifier  # noqa: F401
    _HAS_SKLEARN = True
except Exception:  # pragma: no cover
    _HAS_SKLEARN = False


class MLAgent(BaseAgent):
    name = "ml"

    def __init__(
        self,
        weight: float = 0.25,
        min_samples: int = 120,
        feature_window: int = 20,
    ):
        super().__init__(weight=weight)
        self.min_samples = min_samples
        self.feature_window = feature_window
        self._models: Dict[str, object] = {}   # asset -> trained model
        self._scalers: Dict[str, np.ndarray] = {}

    # ------------------------ Feature engineering ------------------

    def _make_features(self, df: pd.DataFrame) -> pd.DataFrame:
        x = pd.DataFrame(index=df.index)
        close = df["close"]
        x["ret_1"] = close.pct_change(1)
        x["ret_3"] = close.pct_change(3)
        x["ret_5"] = close.pct_change(5)
        x["ret_10"] = close.pct_change(10)
        x["ma_fast"] = close.rolling(5).mean() / close - 1
        x["ma_slow"] = close.rolling(20).mean() / close - 1
        x["vol_5"] = close.pct_change().rolling(5).std()
        x["vol_20"] = close.pct_change().rolling(20).std()
        x["range"] = (df["high"] - df["low"]) / close
        x["upper_wick"] = (df["high"] - df[["open", "close"]].max(axis=1)) / close
        x["lower_wick"] = (df[["open", "close"]].min(axis=1) - df["low"]) / close
        x["volume_z"] = (
            (df["volume"] - df["volume"].rolling(20).mean())
            / df["volume"].rolling(20).std().replace(0, np.nan)
        )
        x = x.replace([np.inf, -np.inf], np.nan)
        return x

    def _make_target(self, df: pd.DataFrame, horizon: int = 1) -> pd.Series:
        # 1 if price is higher after `horizon` bars, else 0
        future_close = df["close"].shift(-horizon)
        return (future_close > df["close"]).astype(int)

    # ------------------------- Training ----------------------------

    def _train(self, asset: str, df: pd.DataFrame) -> Optional[object]:
        if not _HAS_SKLEARN:
            return None
        features = self._make_features(df)
        target = self._make_target(df)
        data = features.join(target.rename("y")).dropna()
        if len(data) < self.min_samples:
            return None
        X = data.drop(columns=["y"]).values
        y = data["y"].values
        from sklearn.ensemble import GradientBoostingClassifier

        model = GradientBoostingClassifier(
            n_estimators=80,
            max_depth=3,
            learning_rate=0.08,
            subsample=0.9,
            random_state=42,
        )
        try:
            model.fit(X, y)
        except Exception as exc:  # pragma: no cover
            self.log.warning("ML training failed for {}: {}", asset, exc)
            return None
        self._models[asset] = model
        return model

    # ------------------------ Inference ----------------------------

    async def analyze(self, ctx: AgentContext) -> SignalVote:
        if not _HAS_SKLEARN:
            return self._hold("scikit-learn not installed; ML agent inactive.", 0.0)

        df = ctx.candles
        if df is None or len(df) < self.min_samples:
            return self._hold(
                f"Insufficient history ({0 if df is None else len(df)} < {self.min_samples}).",
                0.1,
            )

        model = self._models.get(ctx.asset) or self._train(ctx.asset, df)
        if model is None:
            return self._hold("ML model unavailable or training failed.", 0.1)

        features = self._make_features(df).dropna()
        if features.empty:
            return self._hold("Feature pipeline produced no rows.", 0.1)
        X_last = features.iloc[[-1]].values

        try:
            proba_up = float(model.predict_proba(X_last)[0, 1])
        except Exception as exc:
            return self._hold(f"ML predict failed: {exc}", 0.1)

        # Convert probability to directional vote
        direction = "CALL" if proba_up >= 0.5 else "PUT"
        confidence = abs(proba_up - 0.5) * 2.0   # 0..1
        reasoning = (
            f"GBC P(up)={proba_up:.3f} -> {direction} "
            f"(confidence={confidence:.2f}, samples={len(features)})"
        )
        return self._vote(direction, confidence, reasoning, {"p_up": round(proba_up, 4)})
