"""High-level ML training helpers."""

from __future__ import annotations

from typing import Any, Tuple

import numpy as np
import pandas as pd

from .features import build_basic_feature_frame


def prepare_xy(df: pd.DataFrame, horizon: int = 1) -> Tuple[np.ndarray, np.ndarray]:
    """Build (X, y) from an OHLCV DataFrame for binary up/down classification."""
    feats = build_basic_feature_frame(df)
    target = (df["close"].shift(-horizon) > df["close"]).astype(int)
    joined = feats.join(target.rename("y")).dropna()
    X = joined.drop(columns=["y"]).values
    y = joined["y"].values
    return X, y


def train_model(model: Any, df: pd.DataFrame, horizon: int = 1) -> Any:
    X, y = prepare_xy(df, horizon=horizon)
    if len(X) == 0:
        raise ValueError("Not enough data to train.")
    model.fit(X, y)
    return model
