"""Lightweight per-user trade tracker used for live dashboards."""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Deque, Dict, List


@dataclass
class TradeSnapshot:
    asset: str
    direction: str
    amount: float
    pnl: float
    result: str
    at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class TradeTracker:
    """In-memory ring-buffer of recent trades per user for quick stats."""

    def __init__(self, max_per_user: int = 200):
        self.max_per_user = max_per_user
        self._by_user: Dict[int, Deque[TradeSnapshot]] = defaultdict(
            lambda: deque(maxlen=max_per_user)
        )

    def record(self, user_id: int, snap: TradeSnapshot) -> None:
        self._by_user[user_id].append(snap)

    def list(self, user_id: int) -> List[TradeSnapshot]:
        return list(self._by_user[user_id])

    def summary(self, user_id: int) -> Dict[str, float]:
        trades = self._by_user.get(user_id, [])
        if not trades:
            return {"count": 0, "wins": 0, "losses": 0, "win_rate": 0.0, "pnl": 0.0}
        wins = sum(1 for t in trades if t.result == "WIN")
        losses = sum(1 for t in trades if t.result == "LOSS")
        pnl = sum(t.pnl for t in trades)
        return {
            "count": len(trades),
            "wins": wins,
            "losses": losses,
            "win_rate": wins / max(1, wins + losses),
            "pnl": round(pnl, 2),
        }
