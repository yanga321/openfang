"""Candlestick & chart pattern detection.

This module implements a lightweight, dependency-free pattern detector
covering the most useful signals for short-duration binary trades:

  * Engulfing (bullish / bearish)
  * Hammer / Shooting star
  * Doji
  * Three white soldiers / three black crows
  * Swing-point Support / Resistance

A simplified harmonic pattern scaffold is included — it scans the last
swing points and checks Fibonacci ratios of a generic XABCD structure.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd


@dataclass
class PatternHit:
    name: str
    direction: str  # CALL / PUT / NEUTRAL
    confidence: float
    index: int


class PatternDetector:
    """Detect candlestick and simple harmonic patterns in OHLCV data."""

    def __init__(self, swing_lookback: int = 5):
        self.swing_lookback = swing_lookback

    # ---------------------- Candlesticks ---------------------------

    def detect_candlesticks(self, df: pd.DataFrame) -> List[PatternHit]:
        if df is None or len(df) < 3:
            return []
        hits: List[PatternHit] = []
        o, h, l, c = (df[x].values for x in ("open", "high", "low", "close"))
        n = len(df)

        for i in range(2, n):
            body = abs(c[i] - o[i])
            range_ = max(1e-9, h[i] - l[i])
            upper_wick = h[i] - max(c[i], o[i])
            lower_wick = min(c[i], o[i]) - l[i]

            # --- Doji ---
            if body / range_ < 0.1:
                hits.append(
                    PatternHit(
                        "doji", "NEUTRAL",
                        confidence=0.4, index=i,
                    )
                )

            # --- Hammer (bullish reversal after downtrend) ---
            if (
                lower_wick > 2 * body
                and upper_wick < body
                and c[i] > o[i]
                and c[i - 1] < o[i - 1]
            ):
                hits.append(PatternHit("hammer", "CALL", 0.65, i))

            # --- Shooting Star (bearish reversal) ---
            if (
                upper_wick > 2 * body
                and lower_wick < body
                and c[i] < o[i]
                and c[i - 1] > o[i - 1]
            ):
                hits.append(PatternHit("shooting_star", "PUT", 0.65, i))

            # --- Engulfing ---
            if (
                c[i - 1] < o[i - 1]                    # prev bearish
                and c[i] > o[i]                         # curr bullish
                and c[i] >= o[i - 1]
                and o[i] <= c[i - 1]
            ):
                hits.append(PatternHit("bullish_engulfing", "CALL", 0.7, i))
            if (
                c[i - 1] > o[i - 1]
                and c[i] < o[i]
                and o[i] >= c[i - 1]
                and c[i] <= o[i - 1]
            ):
                hits.append(PatternHit("bearish_engulfing", "PUT", 0.7, i))

        # Three white soldiers / black crows — only check the last window
        if n >= 3:
            last3 = slice(n - 3, n)
            closes = c[last3]
            opens = o[last3]
            if all(closes > opens) and np.all(np.diff(closes) > 0):
                hits.append(PatternHit("three_white_soldiers", "CALL", 0.75, n - 1))
            if all(closes < opens) and np.all(np.diff(closes) < 0):
                hits.append(PatternHit("three_black_crows", "PUT", 0.75, n - 1))
        return hits

    # -------------------- Support / Resistance ---------------------

    def swing_levels(self, df: pd.DataFrame) -> Dict[str, float]:
        """Return nearest swing high/low levels and distance from close."""
        if df is None or len(df) < self.swing_lookback * 2 + 1:
            return {}
        highs = df["high"].values
        lows = df["low"].values
        w = self.swing_lookback

        swing_highs: List[float] = []
        swing_lows: List[float] = []
        for i in range(w, len(df) - w):
            if highs[i] == max(highs[i - w : i + w + 1]):
                swing_highs.append(float(highs[i]))
            if lows[i] == min(lows[i - w : i + w + 1]):
                swing_lows.append(float(lows[i]))
        if not swing_highs or not swing_lows:
            return {}
        close = float(df["close"].iloc[-1])
        nearest_resistance = min(
            [h for h in swing_highs if h >= close],
            default=max(swing_highs),
        )
        nearest_support = max(
            [ll for ll in swing_lows if ll <= close],
            default=min(swing_lows),
        )
        return {
            "support": nearest_support,
            "resistance": nearest_resistance,
            "to_support_pct": (close - nearest_support) / close,
            "to_resistance_pct": (nearest_resistance - close) / close,
        }

    # --------------------- Harmonic patterns -----------------------

    HARMONIC_RATIOS = {
        "Gartley":   {"AB_XA": 0.618, "BC_AB": (0.382, 0.886), "CD_BC": (1.13, 1.618), "XD_XA": 0.786},
        "Butterfly": {"AB_XA": 0.786, "BC_AB": (0.382, 0.886), "CD_BC": (1.618, 2.618), "XD_XA": 1.27},
        "Bat":       {"AB_XA": (0.382, 0.5), "BC_AB": (0.382, 0.886), "CD_BC": (1.618, 2.618), "XD_XA": 0.886},
        "Crab":      {"AB_XA": (0.382, 0.618), "BC_AB": (0.382, 0.886), "CD_BC": (2.24, 3.618), "XD_XA": 1.618},
    }

    def detect_harmonics(self, df: pd.DataFrame, tolerance: float = 0.08) -> List[PatternHit]:
        """Very lightweight harmonic screener based on last 5 swings."""
        swings = self._find_swings(df)
        if len(swings) < 5:
            return []
        X, A, B, C, D = swings[-5:]
        hits: List[PatternHit] = []

        xa = abs(A[1] - X[1])
        ab = abs(B[1] - A[1])
        bc = abs(C[1] - B[1])
        cd = abs(D[1] - C[1])

        if xa == 0 or ab == 0 or bc == 0:
            return []

        ab_xa = ab / xa
        bc_ab = bc / ab
        cd_bc = cd / bc
        xd_xa = abs(D[1] - X[1]) / xa

        for name, r in self.HARMONIC_RATIOS.items():
            if self._within(ab_xa, r["AB_XA"], tolerance) \
               and self._within(bc_ab, r["BC_AB"], tolerance) \
               and self._within(cd_bc, r["CD_BC"], tolerance) \
               and self._within(xd_xa, r["XD_XA"], tolerance):
                # Bullish if D < A, bearish otherwise (simplified)
                direction = "CALL" if D[1] < A[1] else "PUT"
                hits.append(PatternHit(name.lower(), direction, 0.6, D[0]))
        return hits

    def _find_swings(self, df: pd.DataFrame) -> List[Tuple[int, float]]:
        w = self.swing_lookback
        swings: List[Tuple[int, float]] = []
        if df is None or len(df) < w * 2 + 1:
            return swings
        highs = df["high"].values
        lows = df["low"].values
        for i in range(w, len(df) - w):
            if highs[i] == max(highs[i - w : i + w + 1]):
                swings.append((i, float(highs[i])))
            if lows[i] == min(lows[i - w : i + w + 1]):
                swings.append((i, float(lows[i])))
        return swings

    @staticmethod
    def _within(value: float, target, tol: float) -> bool:
        if isinstance(target, tuple):
            lo, hi = target
            return lo * (1 - tol) <= value <= hi * (1 + tol)
        return abs(value - target) / max(target, 1e-9) <= tol
