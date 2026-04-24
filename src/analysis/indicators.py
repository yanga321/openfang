"""Technical indicator engine.

Computes the indicator set defined in the architecture doc (trend,
momentum, volatility, volume) using pandas + the `ta` library where
available and hand-rolled fallbacks otherwise. All functions are pure
and operate on a DataFrame with columns: open, high, low, close, volume.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from ..config.constants import (
    BB_STD_MULTIPLIER,
    MIN_CANDLES_FOR_ANALYSIS,
    RSI_CENTER,
    RSI_OVERBOUGHT,
    RSI_OVERSOLD,
)
from ..utils import get_logger

log = get_logger("indicators")

try:  # optional dependency
    import ta  # noqa: F401
    _HAS_TA = True
except Exception:  # pragma: no cover
    _HAS_TA = False


# ------------------------- Pure helpers ----------------------------


def ema(series: pd.Series, length: int) -> pd.Series:
    return series.ewm(span=length, adjust=False).mean()


def sma(series: pd.Series, length: int) -> pd.Series:
    return series.rolling(length).mean()


def rsi(series: pd.Series, length: int = 14) -> pd.Series:
    delta = series.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)
    avg_gain = gain.ewm(alpha=1.0 / length, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1.0 / length, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    out = 100 - (100 / (1 + rs))
    return out.fillna(50.0)


def macd(
    series: pd.Series,
    fast: int = 12,
    slow: int = 26,
    signal: int = 9,
) -> pd.DataFrame:
    ema_fast = ema(series, fast)
    ema_slow = ema(series, slow)
    macd_line = ema_fast - ema_slow
    signal_line = ema(macd_line, signal)
    hist = macd_line - signal_line
    return pd.DataFrame({"macd": macd_line, "signal": signal_line, "hist": hist})


def bollinger_bands(
    series: pd.Series,
    length: int = 20,
    std: float = BB_STD_MULTIPLIER,
) -> pd.DataFrame:
    mid = series.rolling(length).mean()
    sd = series.rolling(length).std(ddof=0)
    upper = mid + std * sd
    lower = mid - std * sd
    width = (upper - lower) / mid
    return pd.DataFrame(
        {"bb_mid": mid, "bb_upper": upper, "bb_lower": lower, "bb_width": width}
    )


def atr(df: pd.DataFrame, length: int = 14) -> pd.Series:
    high, low, close = df["high"], df["low"], df["close"]
    prev_close = close.shift(1)
    tr = pd.concat(
        [
            (high - low).abs(),
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    return tr.ewm(alpha=1.0 / length, adjust=False).mean()


def stochastic(df: pd.DataFrame, k: int = 14, d: int = 3) -> pd.DataFrame:
    low_min = df["low"].rolling(k).min()
    high_max = df["high"].rolling(k).max()
    denom = (high_max - low_min).replace(0, np.nan)
    stoch_k = 100 * (df["close"] - low_min) / denom
    stoch_d = stoch_k.rolling(d).mean()
    return pd.DataFrame({"stoch_k": stoch_k, "stoch_d": stoch_d}).fillna(50.0)


def obv(df: pd.DataFrame) -> pd.Series:
    direction = np.sign(df["close"].diff().fillna(0.0))
    return (direction * df["volume"]).cumsum()


def vwap(df: pd.DataFrame) -> pd.Series:
    tp = (df["high"] + df["low"] + df["close"]) / 3.0
    cum_vol = df["volume"].cumsum().replace(0, np.nan)
    return (tp * df["volume"]).cumsum() / cum_vol


def adx(df: pd.DataFrame, length: int = 14) -> pd.Series:
    up = df["high"].diff()
    down = -df["low"].diff()
    plus_dm = np.where((up > down) & (up > 0), up, 0.0)
    minus_dm = np.where((down > up) & (down > 0), down, 0.0)
    tr = atr(df, length)
    plus_di = 100 * pd.Series(plus_dm, index=df.index).ewm(
        alpha=1 / length, adjust=False
    ).mean() / tr
    minus_di = 100 * pd.Series(minus_dm, index=df.index).ewm(
        alpha=1 / length, adjust=False
    ).mean() / tr
    dx = (abs(plus_di - minus_di) / (plus_di + minus_di).replace(0, np.nan)) * 100
    return dx.ewm(alpha=1 / length, adjust=False).mean().fillna(0.0)


# ------------------------ Indicator bundle -------------------------


@dataclass
class IndicatorBundle:
    """All indicators computed for a given OHLCV frame.

    All attributes are the *latest* scalar values. The raw DataFrame
    (with all history) is available in `df`.
    """

    df: pd.DataFrame
    close: float = 0.0
    ema_fast: float = 0.0
    ema_mid: float = 0.0
    ema_slow: float = 0.0
    sma_200: float = 0.0
    rsi: float = 50.0
    macd: float = 0.0
    macd_signal: float = 0.0
    macd_hist: float = 0.0
    bb_upper: float = 0.0
    bb_mid: float = 0.0
    bb_lower: float = 0.0
    bb_width: float = 0.0
    atr: float = 0.0
    stoch_k: float = 50.0
    stoch_d: float = 50.0
    adx: float = 0.0
    obv: float = 0.0

    trend_score: float = 0.0
    momentum_score: float = 0.0
    volatility_score: float = 0.0

    extra: Dict[str, float] = field(default_factory=dict)

    def summary(self) -> str:
        return (
            f"close={self.close:.5f} RSI={self.rsi:.1f} "
            f"MACD_h={self.macd_hist:+.5f} ADX={self.adx:.1f} "
            f"BBw={self.bb_width:.4f} trend={self.trend_score:+.2f} "
            f"mom={self.momentum_score:+.2f}"
        )


# --------------------------- Engine --------------------------------


class IndicatorEngine:
    """Compute and bundle all technical indicators for a DataFrame."""

    def __init__(
        self,
        ema_fast: int = 7,
        ema_mid: int = 20,
        ema_slow: int = 50,
        rsi_length: int = 14,
        bb_length: int = 20,
    ):
        self.ema_fast = ema_fast
        self.ema_mid = ema_mid
        self.ema_slow = ema_slow
        self.rsi_length = rsi_length
        self.bb_length = bb_length

    def compute(self, df: pd.DataFrame) -> IndicatorBundle:
        if df is None or df.empty or len(df) < MIN_CANDLES_FOR_ANALYSIS:
            return IndicatorBundle(df=df if df is not None else pd.DataFrame())

        out = df.copy()
        close = out["close"]

        out["ema_fast"] = ema(close, self.ema_fast)
        out["ema_mid"] = ema(close, self.ema_mid)
        out["ema_slow"] = ema(close, self.ema_slow)
        out["sma_200"] = sma(close, 200)
        out["rsi"] = rsi(close, self.rsi_length)
        macd_df = macd(close)
        out = out.join(macd_df)
        bb_df = bollinger_bands(close, self.bb_length)
        out = out.join(bb_df)
        out["atr"] = atr(out)
        out = out.join(stochastic(out))
        out["adx"] = adx(out)
        out["obv"] = obv(out)

        last = out.iloc[-1]

        bundle = IndicatorBundle(
            df=out,
            close=float(last["close"]),
            ema_fast=float(last["ema_fast"]),
            ema_mid=float(last["ema_mid"]),
            ema_slow=float(last["ema_slow"]),
            sma_200=float(last["sma_200"]) if not np.isnan(last["sma_200"]) else float(last["close"]),
            rsi=float(last["rsi"]),
            macd=float(last["macd"]),
            macd_signal=float(last["signal"]),
            macd_hist=float(last["hist"]),
            bb_upper=float(last["bb_upper"]),
            bb_mid=float(last["bb_mid"]),
            bb_lower=float(last["bb_lower"]),
            bb_width=float(last["bb_width"]),
            atr=float(last["atr"]),
            stoch_k=float(last["stoch_k"]),
            stoch_d=float(last["stoch_d"]),
            adx=float(last["adx"]),
            obv=float(last["obv"]),
        )

        bundle.trend_score = self._trend_score(bundle)
        bundle.momentum_score = self._momentum_score(bundle)
        bundle.volatility_score = self._volatility_score(bundle)
        return bundle

    # ------------------- Composite scores --------------------------

    def _trend_score(self, b: IndicatorBundle) -> float:
        score = 0.0
        if b.ema_fast > b.ema_mid > b.ema_slow:
            score += 2.0
        elif b.ema_fast < b.ema_mid < b.ema_slow:
            score -= 2.0
        if b.close > b.sma_200:
            score += 0.5
        else:
            score -= 0.5
        if b.adx > 25:
            score *= 1.2  # amplify when trend is strong
        return float(np.clip(score, -3.0, 3.0))

    def _momentum_score(self, b: IndicatorBundle) -> float:
        score = 0.0
        if b.rsi < RSI_OVERSOLD:
            score += 1.5
        elif b.rsi > RSI_OVERBOUGHT:
            score -= 1.5
        elif b.rsi > RSI_CENTER:
            score += 0.5
        else:
            score -= 0.5

        if b.macd_hist > 0:
            score += 1.0
        else:
            score -= 1.0

        if b.stoch_k > b.stoch_d and b.stoch_k < 80:
            score += 0.5
        elif b.stoch_k < b.stoch_d and b.stoch_k > 20:
            score -= 0.5

        return float(np.clip(score, -3.0, 3.0))

    def _volatility_score(self, b: IndicatorBundle) -> float:
        # High BB width / ATR => higher regime volatility (0..1).
        w = max(0.0, min(1.0, b.bb_width * 100))
        return float(w)
