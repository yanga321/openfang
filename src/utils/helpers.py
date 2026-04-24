"""Miscellaneous helper functions."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict


def utcnow() -> datetime:
    """Timezone-aware current UTC datetime."""
    return datetime.now(timezone.utc)


def format_pct(x: float, digits: int = 2) -> str:
    """Format a ratio like 0.1234 as '12.34%'."""
    return f"{x * 100:.{digits}f}%"


def format_money(x: float, currency: str = "$") -> str:
    return f"{currency}{x:,.2f}"


def safe_get(d: Dict[str, Any], *keys: str, default: Any = None) -> Any:
    """Nested dict accessor: safe_get({'a': {'b': 1}}, 'a', 'b') -> 1."""
    cur: Any = d
    for k in keys:
        if not isinstance(cur, dict) or k not in cur:
            return default
        cur = cur[k]
    return cur


def truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)] + "…"
