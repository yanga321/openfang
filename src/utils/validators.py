"""Lightweight input validation helpers."""

from __future__ import annotations

import re
from typing import Iterable

_ASSET_RE = re.compile(r"^[A-Z]{3,6}(?:_otc)?$", re.IGNORECASE)


def is_valid_asset(symbol: str) -> bool:
    """Return True if `symbol` looks like a Pocket Option asset code."""
    return bool(symbol) and bool(_ASSET_RE.match(symbol))


def normalize_asset(symbol: str) -> str:
    """Uppercase and strip whitespace from asset symbol."""
    return symbol.strip().upper().replace(" ", "")


def is_valid_expiry(seconds: int, allowed: Iterable[int]) -> bool:
    return int(seconds) in set(int(x) for x in allowed)


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))
