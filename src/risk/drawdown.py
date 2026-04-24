"""Simple running drawdown tracker."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List


@dataclass
class DrawdownTracker:
    """Tracks peak equity and current drawdown from an equity series."""

    equity: List[float] = field(default_factory=list)
    _peak: float = 0.0

    def update(self, equity: float) -> float:
        """Push a new equity point and return current drawdown (0..1)."""
        self.equity.append(float(equity))
        if equity > self._peak:
            self._peak = float(equity)
        if self._peak <= 0:
            return 0.0
        dd = (self._peak - equity) / self._peak
        return max(0.0, dd)

    @property
    def peak(self) -> float:
        return self._peak

    @property
    def current_drawdown(self) -> float:
        if not self.equity or self._peak <= 0:
            return 0.0
        return max(0.0, (self._peak - self.equity[-1]) / self._peak)

    def reset(self) -> None:
        self.equity.clear()
        self._peak = 0.0
