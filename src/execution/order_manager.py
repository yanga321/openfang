"""OrderManager — wraps Pocket Option client with persistence + risk."""

from __future__ import annotations

import asyncio
from typing import Awaitable, Callable, List, Optional

from ..analysis.signals import Signal
from ..api.pocket_option import PocketOptionClient, TradeOutcome, TradeTicket
from ..database import DatabaseManager, Trade, TradeRepository
from ..database.models import Signal as SignalModel
from ..risk.manager import RiskManager
from ..utils import get_logger

log = get_logger("order_manager")


class OrderManager:
    """Place trades derived from ensemble signals and track outcomes."""

    def __init__(
        self,
        po_client: PocketOptionClient,
        db: DatabaseManager,
        risk: RiskManager,
    ):
        self.po = po_client
        self.db = db
        self.risk = risk
        self._listeners: List[Callable[[TradeOutcome, TradeTicket], Awaitable[None]]] = []

    def on_trade_closed(
        self, cb: Callable[[TradeOutcome, TradeTicket], Awaitable[None]]
    ) -> None:
        self._listeners.append(cb)

    async def _emit_closed(self, outcome: TradeOutcome, ticket: TradeTicket) -> None:
        for cb in list(self._listeners):
            try:
                await cb(outcome, ticket)
            except Exception as exc:  # pragma: no cover
                log.exception("Trade-closed listener failed: {}", exc)

    # ----------------------- Place + persist -----------------------

    async def execute_signal(
        self,
        user_id: int,
        balance: float,
        signal: Signal,
    ) -> Optional[dict]:
        """Evaluate risk, place the trade, persist it, schedule resolution."""
        payout = await self.po.get_payout(signal.asset)
        decision = self.risk.evaluate(
            user_id=user_id,
            confidence=signal.confidence,
            payout=payout,
            balance=balance,
        )
        if not decision.allowed:
            log.info(
                "Signal rejected for user {}: {}", user_id, decision.reason
            )
            return {"placed": False, "reason": decision.reason, "decision": decision}

        ticket = await self.po.place_trade(
            asset=signal.asset,
            direction=signal.direction,
            amount=decision.suggested_amount,
            expiry_seconds=signal.expiry_seconds,
        )

        trade_id = await self._persist_trade(user_id, signal, ticket)
        # Schedule async resolution
        asyncio.create_task(self._resolve_and_update(trade_id, ticket, user_id, balance))
        return {
            "placed": True,
            "ticket": ticket,
            "trade_id": trade_id,
            "decision": decision,
        }

    async def _persist_trade(
        self, user_id: int, signal: Signal, ticket: TradeTicket
    ) -> int:
        async with self.db.session() as session:
            # Persist the signal first so we can reference it.
            sig_row = SignalModel(
                user_id=user_id,
                asset=signal.asset,
                timeframe=signal.timeframe,
                direction=signal.direction,
                confidence=signal.confidence,
                expiry_seconds=signal.expiry_seconds,
                regime=signal.regime,
                strategy=signal.strategy,
                agents_breakdown={
                    v.agent: {
                        "direction": v.direction,
                        "confidence": round(v.confidence, 4),
                    }
                    for v in signal.votes
                },
                reasoning=signal.reasoning,
                price_at_signal=signal.price_at_signal,
            )
            session.add(sig_row)
            await session.commit()
            await session.refresh(sig_row)

            trade = Trade(
                user_id=user_id,
                signal_id=sig_row.id,
                asset=ticket.asset,
                direction=ticket.direction,
                amount=ticket.amount,
                expiry_seconds=ticket.expiry_seconds,
                payout=ticket.payout,
                entry_price=ticket.entry_price,
                is_demo=ticket.is_demo,
                external_order_id=ticket.order_id,
            )
            repo = TradeRepository(session)
            saved = await repo.create(trade)
            return saved.id

    async def _resolve_and_update(
        self,
        trade_id: int,
        ticket: TradeTicket,
        user_id: int,
        balance_before: float,
    ) -> None:
        try:
            outcome = await self.po.resolve_trade(ticket.order_id)
        except Exception as exc:
            log.exception("Trade {} failed to resolve: {}", ticket.order_id, exc)
            return

        async with self.db.session() as session:
            repo = TradeRepository(session)
            await repo.update_result(
                trade_id=trade_id,
                result=outcome.result,
                pnl=outcome.pnl,
                exit_price=outcome.exit_price,
            )
        new_balance = balance_before + outcome.pnl
        self.risk.on_trade_result(user_id, outcome.pnl, new_balance)
        await self._emit_closed(outcome, ticket)
