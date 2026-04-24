"""Shared feature-engineering utilities used by ML models.

Kept minimal and NumPy/pandas-only so it works without torch. The
deep-learning models in `src/ml/models/` reuse these building blocks.
"""

from __future__ import annotations

from typing import List

import numpy as np
import pandas as pd


def log_returns(close: pd.Series) -> pd.Series:
    return np.log(close / close.shift(1))


def rolling_zscore(series: pd.Series, window: int = 20) -> pd.Series:
    mean = series.rolling(window).mean()
    std = series.rolling(window).std(ddof=0).replace(0, np.nan)
    return (series - mean) / std


def build_basic_feature_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Return a standard feature frame for GBDT-style models."""
    x = pd.DataFrame(index=df.index)
    x["logret_1"] = log_returns(df["close"])
    x["logret_3"] = np.log(df["close"] / df["close"].shift(3))
    x["logret_10"] = np.log(df["close"] / df["close"].shift(10))
    x["vol_20"] = x["logret_1"].rolling(20).std()
    x["range_pct"] = (df["high"] - df["low"]) / df["close"]
    x["close_z"] = rolling_zscore(df["close"], 50)
    x["volume_z"] = rolling_zscore(df["volume"], 50)
    return x.replace([np.inf, -np.inf], np.nan).dropna()


def windowed_sequences(
    df: pd.DataFrame,
    feature_cols: List[str],
    window: int,
    horizon: int = 1,
):
    """Return (X, y) where X is (N, window, F) and y is the sign of the
    future return `horizon` bars ahead. Used by LSTM/Transformer models."""
    values = df[feature_cols].values
    future_close = df["close"].shift(-horizon).values
    now_close = df["close"].values

    X_list, y_list = [], []
    for i in range(window, len(df) - horizon):
        X_list.append(values[i - window : i])
        y_list.append(1 if future_close[i] > now_close[i] else 0)
    if not X_list:
        return np.empty((0, window, len(feature_cols))), np.empty((0,))
    return np.stack(X_list), np.asarray(y_list)
