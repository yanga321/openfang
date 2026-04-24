"""Risk Manager — the single gatekeeper for every trade.

Responsibilities:
  * Enforce hard limits (daily loss, drawdown, consecutive losses).
  * Compute position size via Kelly sizer.
  * Track cooldowns after loss streaks.
  * Expose circuit breakers used by the agent coordinator.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Dict, Optional

from ..utils import get_logger
from .drawdown import DrawdownTracker
from .limits import RiskDecision, RiskLimits
from .position_sizer import KellyPositionSizer

log = get_logger("risk")


@dataclass
class UserRiskState:
    """Per-user real-time risk state kept in memory."""

    balance: float = 1000.0
    starting_equity_today: float = 1000.0
    realized_pnl_today: float = 0.0
    consecutive_losses: int = 0
    last_loss_ts: float = 0.0
    cooldown_until: float = 0.0
    halted_today: bool = False
    drawdown: DrawdownTracker = field(default_factory=DrawdownTracker)

    def on_new_day(self, balance: float) -> None:
        self.starting_equity_today = balance
        self.realized_pnl_today = 0.0
        self.halted_today = False

    def on_trade_result(self, pnl: float, balance: float) -> None:
        self.balance = balance
        self.realized_pnl_today += pnl
        self.drawdown.update(balance)
        if pnl < 0:
            self.consecutive_losses += 1
            self.last_loss_ts = time.time()
        elif pnl > 0:
            self.consecutive_losses = 0


class RiskManager:
    """Composable risk manager used by the agent coordinator."""

    def __init__(
        self,
        limits: Optional[RiskLimits] = None,
        sizer: Optional[KellyPositionSizer] = None,
    ):
        self.limits = limits or RiskLimits()
        self.sizer = sizer or KellyPositionSizer(
            kelly_fraction=0.25,
            min_risk=0.005,
            max_risk=self.limits.max_risk_per_trade,
        )
        self._state: Dict[int, UserRiskState] = {}

    # --------------------------- State -----------------------------

    def state_for(self, user_id: int, balance: Optional[float] = None) -> UserRiskState:
        st = self._state.get(user_id)
        if st is None:
            st = UserRiskState(balance=balance or 1000.0, starting_equity_today=balance or 1000.0)
            st.drawdown.update(st.balance)
            self._state[user_id] = st
        elif balance is not None:
            st.balance = balance
        return st

    # -------------------------- Evaluate ---------------------------

    def evaluate(
        self,
        user_id: int,
        confidence: float,
        payout: float,
        balance: float,
    ) -> RiskDecision:
        """Decide whether a signal may be traded and with what size."""
        st = self.state_for(user_id, balance)
        now = time.time()

        # 1) Trading halted today?
        if st.halted_today:
            return RiskDecision(
                allowed=False,
                reason="Trading halted for today (daily loss limit reached).",
                severity="CRITICAL",
            )

        # 2) In cooldown?
        if st.cooldown_until > now:
            remaining = int(st.cooldown_until - now)
            return RiskDecision(
                allowed=False,
                reason=f"Cooldown active for {remaining}s after loss streak.",
                severity="WARNING",
                cooldown_until=st.cooldown_until,
            )

        # 3) Too many consecutive losses?
        if st.consecutive_losses >= self.limits.max_consecutive_losses:
            st.cooldown_until = now + self.limits.cooldown_minutes * 60
            return RiskDecision(
                allowed=False,
                reason=(
                    f"Consecutive loss limit hit ({st.consecutive_losses}). "
                    f"Entering {self.limits.cooldown_minutes}m cooldown."
                ),
                severity="WARNING",
                cooldown_until=st.cooldown_until,
            )

        # 4) Drawdown exceeded?
        if st.drawdown.current_drawdown >= self.limits.max_drawdown:
            st.halted_today = True
            return RiskDecision(
                allowed=False,
                reason=(
                    f"Max drawdown {st.drawdown.current_drawdown:.1%} exceeded "
                    f"threshold {self.limits.max_drawdown:.1%}."
                ),
                severity="CRITICAL",
            )

        # 5) Daily loss limit?
        if st.starting_equity_today > 0:
            daily_loss_pct = -st.realized_pnl_today / st.starting_equity_today
            if daily_loss_pct >= self.limits.daily_loss_limit:
                st.halted_today = True
                return RiskDecision(
                    allowed=False,
                    reason=(
                        f"Daily loss limit hit ({daily_loss_pct:.1%} ≥ "
                        f"{self.limits.daily_loss_limit:.1%})."
                    ),
                    severity="CRITICAL",
                )

        # 6) Payout / confidence gates
        if payout < self.limits.min_payout:
            return RiskDecision(
                allowed=False,
                reason=f"Payout {payout:.2f} below minimum {self.limits.min_payout:.2f}.",
                severity="INFO",
            )
        if confidence < self.limits.min_confidence:
            return RiskDecision(
                allowed=False,
                reason=(
                    f"Signal confidence {confidence:.2f} below minimum "
                    f"{self.limits.min_confidence:.2f}."
                ),
                severity="INFO",
            )

        # 7) Position sizing
        sizing = self.sizer.size(
            balance=balance,
            win_probability=confidence,
            payout=payout,
        )
        if sizing.amount <= 0:
            return RiskDecision(
                allowed=False,
                reason="Kelly fraction non-positive, skipping trade.",
                severity="INFO",
            )

        return RiskDecision(
            allowed=True,
            reason="OK",
            suggested_amount=sizing.amount,
            risk_fraction=sizing.risk_fraction,
        )

    # ---------------------- Post-trade update ----------------------

    def on_trade_result(self, user_id: int, pnl: float, balance: float) -> None:
        st = self.state_for(user_id, balance)
        st.on_trade_result(pnl, balance)
        log.info(
            "Risk update user={} pnl={:.2f} balance={:.2f} consec_losses={} dd={:.2%}",
            user_id, pnl, balance, st.consecutive_losses, st.drawdown.current_drawdown,
        )
