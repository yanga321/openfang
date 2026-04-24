"""Trading-domain constants shared across the codebase."""

from __future__ import annotations

from enum import Enum
from typing import Dict, List


# --------------------------- Enumerations ---------------------------

class TradeDirection(str, Enum):
    CALL = "CALL"
    PUT = "PUT"
    HOLD = "HOLD"


class TradeResult(str, Enum):
    WIN = "WIN"
    LOSS = "LOSS"
    PENDING = "PENDING"
    CANCELLED = "CANCELLED"


class MarketRegime(str, Enum):
    TRENDING_UP = "TRENDING_UP"
    TRENDING_DOWN = "TRENDING_DOWN"
    RANGING = "RANGING"
    VOLATILE = "VOLATILE"
    BREAKOUT = "BREAKOUT"
    REVERSAL = "REVERSAL"


class StrategyType(str, Enum):
    MOMENTUM = "MOMENTUM"
    MEAN_REVERSION = "MEAN_REVERSION"
    BREAKOUT = "BREAKOUT"
    RANGE_TRADING = "RANGE_TRADING"


class Timeframe(str, Enum):
    S5 = "5s"
    S15 = "15s"
    S30 = "30s"
    M1 = "1m"
    M5 = "5m"
    M15 = "15m"
    M30 = "30m"
    H1 = "1h"
    H4 = "4h"
    D1 = "1d"


# --------------------------- Mappings ------------------------------

TIMEFRAME_SECONDS: Dict[Timeframe, int] = {
    Timeframe.S5: 5,
    Timeframe.S15: 15,
    Timeframe.S30: 30,
    Timeframe.M1: 60,
    Timeframe.M5: 300,
    Timeframe.M15: 900,
    Timeframe.M30: 1800,
    Timeframe.H1: 3600,
    Timeframe.H4: 14400,
    Timeframe.D1: 86400,
}

# Default asset universe for Pocket Option OTC trading.
DEFAULT_ASSETS: List[str] = [
    "EURUSD_otc",
    "GBPUSD_otc",
    "USDJPY_otc",
    "AUDUSD_otc",
    "USDCAD_otc",
    "NZDUSD_otc",
    "USDCHF_otc",
    "EURJPY_otc",
]

# Expiry options offered to the user (seconds).
EXPIRY_OPTIONS_SECONDS: List[int] = [60, 120, 180, 300, 600, 900, 1800, 3600]


# --------------------- Agent / Ensemble weights --------------------

DEFAULT_AGENT_WEIGHTS: Dict[str, float] = {
    "technical": 0.30,
    "ml": 0.25,
    "pattern": 0.15,
    "harmonic": 0.10,
    "regime": 0.10,
    "sentiment": 0.10,
}


# --------------------- Technical-analysis rules --------------------

RSI_OVERSOLD = 30
RSI_OVERBOUGHT = 70
RSI_CENTER = 50

BB_STD_MULTIPLIER = 2.0

# Minimum number of candles required for indicator calculations.
MIN_CANDLES_FOR_ANALYSIS = 50

# Ensemble consensus threshold (0..1).
CONSENSUS_THRESHOLD = 0.6
