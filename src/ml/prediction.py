"""Thin inference wrapper around trained ML models."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from .features import build_basic_feature_frame


def predict_up_probability(model: Any, df: pd.DataFrame) -> float:
    """Return P(next bar up) from a trained classifier."""
    feats = build_basic_feature_frame(df)
    if feats.empty:
        return 0.5
    X = feats.iloc[[-1]].values
    try:
        return float(model.predict_proba(X)[0, 1])
    except Exception:
        preds = model.predict(X)
        return float(np.mean(preds))
