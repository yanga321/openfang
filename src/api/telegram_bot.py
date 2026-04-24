"""Telegram bot interface for Project Omega.

Built on top of `python-telegram-bot` v21 (async). Public commands:

    /start           Register / greet user
    /help            Show help text
    /signal ASSET    Generate a signal (default EURUSD_otc, 1m, 5m expiry)
    /trade ASSET     Generate a signal and, if allowed by risk, execute it
    /auto on|off     Toggle auto-trading mode
    /risk X          Set per-trade risk (e.g. 0.02)
    /stats           Show live performance stats
    /balance         Show current balance
    /status          Show system status
    /assets          Show available assets
    /stop            Emergency stop
"""

from __future__ import annotations

import asyncio
from typing import Dict, List, Optional

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from ..agents.coordinator import MasterCoordinator
from ..analysis.signals import Signal
from ..api.pocket_option import PocketOptionClient, TradeOutcome, TradeTicket
from ..config import get_settings
from ..config.constants import DEFAULT_ASSETS, EXPIRY_OPTIONS_SECONDS, Timeframe
from ..database import DatabaseManager, UserRepository
from ..execution.order_manager import OrderManager
from ..execution.trade_tracker import TradeSnapshot, TradeTracker
from ..execution.performance import PerformanceAnalytics
from ..risk.manager import RiskManager
from ..utils import get_logger
from ..utils.helpers import format_money, format_pct
from ..utils.validators import is_valid_asset, normalize_asset

log = get_logger("telegram")


class TelegramTradingBot:
    """Composition root: wires every subsystem behind a Telegram front-end."""

    def __init__(
        self,
        token: str,
        coordinator: MasterCoordinator,
        po_client: PocketOptionClient,
        db: DatabaseManager,
        risk: RiskManager,
        order_manager: OrderManager,
        tracker: Optional[TradeTracker] = None,
    ):
        self.token = token
        self.settings = get_settings()
        self.coordinator = coordinator
        self.po = po_client
        self.db = db
        self.risk = risk
        self.order_manager = order_manager
        self.tracker = tracker or TradeTracker()

        # user_id -> last generated signal (for /trade confirm flows)
        self._pending: Dict[int, Signal] = {}
        # user_id -> auto-trade setting (in-memory mirror of DB)
        self._auto: Dict[int, bool] = {}
        # user_id -> balance snapshot (starts from User.balance in DB)
        self._balances: Dict[int, float] = {}

        self.app: Application = Application.builder().token(self.token).build()
        self._register_handlers()

        # Wire in trade-closed notifications
        self.order_manager.on_trade_closed(self._on_trade_closed)

    # ----------------------- Auth helpers --------------------------

    def _is_allowed(self, user_id: int) -> bool:
        allowed = self.settings.allowed_user_id_list
        if not allowed:
            # If no allow-list configured, accept anyone (dev mode).
            return True
        return user_id in allowed

    async def _ensure_user(self, update: Update) -> Optional[int]:
        tg_user = update.effective_user
        if tg_user is None:
            return None
        if not self._is_allowed(tg_user.id):
            if update.message:
                await update.message.reply_text(
                    "⛔ You are not authorised to use this bot."
                )
            return None

        async with self.db.session() as session:
            repo = UserRepository(session)
            user = await repo.get_or_create(
                telegram_id=tg_user.id,
                username=tg_user.username,
                first_name=tg_user.first_name,
                last_name=tg_user.last_name,
                is_admin=(tg_user.id == self.settings.admin_user_id),
            )
        # Seed balance cache
        self._balances.setdefault(user.id, user.balance)
        self._auto.setdefault(user.id, user.auto_trade_enabled)
        return user.id

    # ---------------------- Handler wiring -------------------------

    def _register_handlers(self) -> None:
        app = self.app
        app.add_handler(CommandHandler("start", self.cmd_start))
        app.add_handler(CommandHandler("help", self.cmd_help))
        app.add_handler(CommandHandler("assets", self.cmd_assets))
        app.add_handler(CommandHandler("signal", self.cmd_signal))
        app.add_handler(CommandHandler("trade", self.cmd_trade))
        app.add_handler(CommandHandler("auto", self.cmd_auto))
        app.add_handler(CommandHandler("risk", self.cmd_risk))
        app.add_handler(CommandHandler("balance", self.cmd_balance))
        app.add_handler(CommandHandler("stats", self.cmd_stats))
        app.add_handler(CommandHandler("status", self.cmd_status))
        app.add_handler(CommandHandler("stop", self.cmd_stop))
        app.add_handler(CallbackQueryHandler(self.on_callback))
        app.add_handler(MessageHandler(filters.COMMAND, self.unknown))

    # ---------------------- Command handlers -----------------------

    async def cmd_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        user_id = await self._ensure_user(update)
        if user_id is None:
            return
        mode = "DEMO" if self.settings.po_is_demo else "LIVE"
        txt = (
            "🚀 *Welcome to Project Omega*\n"
            "_AI-powered Pocket Options trading bot_\n\n"
            f"Mode: *{mode}*\n"
            f"Auto-trade: *{'ON' if self._auto.get(user_id) else 'OFF'}*\n"
            f"Balance: *{format_money(self._balances.get(user_id, 0))}*\n\n"
            "Use /help to see all commands."
        )
        await update.message.reply_text(txt, parse_mode=ParseMode.MARKDOWN)

    async def cmd_help(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self._ensure_user(update):
            return
        txt = (
            "*Available commands:*\n"
            "/signal `ASSET` – generate AI signal (e.g. `/signal EURUSD_otc`)\n"
            "/trade `ASSET` – generate + execute trade after confirmation\n"
            "/auto on|off – toggle autonomous trading\n"
            "/risk `0.02` – set per-trade risk fraction\n"
            "/balance – show current balance\n"
            "/stats – show performance summary\n"
            "/status – show system status\n"
            "/assets – list available assets\n"
            "/stop – emergency halt\n"
        )
        await update.message.reply_text(txt, parse_mode=ParseMode.MARKDOWN)

    async def cmd_assets(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self._ensure_user(update):
            return
        listing = "\n".join(f"• `{a}`" for a in DEFAULT_ASSETS)
        await update.message.reply_text(
            "*Supported assets:*\n" + listing, parse_mode=ParseMode.MARKDOWN
        )

    async def cmd_signal(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        user_id = await self._ensure_user(update)
        if user_id is None:
            return
        asset = self._parse_asset(context.args)
        await update.message.reply_text(f"🔍 Analysing *{asset}*…", parse_mode=ParseMode.MARKDOWN)
        signal = await self.coordinator.generate_signal(
            asset=asset, timeframe=Timeframe.M1, expiry_seconds=self.settings.default_expiry_seconds
        )
        self._pending[user_id] = signal
        await update.message.reply_text(
            self._render_signal(signal),
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=self._signal_keyboard(signal),
        )

    async def cmd_trade(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        user_id = await self._ensure_user(update)
        if user_id is None:
            return
        asset = self._parse_asset(context.args)
        await update.message.reply_text(f"🧠 Building signal for *{asset}*…", parse_mode=ParseMode.MARKDOWN)
        signal = await self.coordinator.generate_signal(
            asset=asset, timeframe=Timeframe.M1, expiry_seconds=self.settings.default_expiry_seconds
        )
        self._pending[user_id] = signal
        if signal.direction == "HOLD":
            await update.message.reply_text(
                self._render_signal(signal), parse_mode=ParseMode.MARKDOWN
            )
            return
        # Execute immediately if auto-trade is on, otherwise ask for confirmation.
        if self._auto.get(user_id):
            await self._do_execute(update, user_id, signal)
        else:
            await update.message.reply_text(
                self._render_signal(signal),
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=self._signal_keyboard(signal),
            )

    async def cmd_auto(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        user_id = await self._ensure_user(update)
        if user_id is None:
            return
        args = context.args or []
        if not args or args[0].lower() not in {"on", "off"}:
            await update.message.reply_text("Usage: /auto on | /auto off")
            return
        enabled = args[0].lower() == "on"
        self._auto[user_id] = enabled
        async with self.db.session() as session:
            await UserRepository(session).set_auto_trade(user_id, enabled)
        await update.message.reply_text(
            f"🤖 Auto-trade is now *{'ON' if enabled else 'OFF'}*.",
            parse_mode=ParseMode.MARKDOWN,
        )

    async def cmd_risk(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        user_id = await self._ensure_user(update)
        if user_id is None:
            return
        args = context.args or []
        if not args:
            await update.message.reply_text("Usage: /risk 0.02  (i.e. 2% per trade)")
            return
        try:
            risk = float(args[0])
        except ValueError:
            await update.message.reply_text("Invalid number.")
            return
        risk = max(0.001, min(self.settings.max_risk_per_trade, risk))
        async with self.db.session() as session:
            await UserRepository(session).set_risk_per_trade(user_id, risk)
        await update.message.reply_text(
            f"✅ Risk per trade set to *{format_pct(risk)}*.",
            parse_mode=ParseMode.MARKDOWN,
        )

    async def cmd_balance(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        user_id = await self._ensure_user(update)
        if user_id is None:
            return
        bal = self._balances.get(user_id, 0.0)
        await update.message.reply_text(
            f"💰 Balance: *{format_money(bal)}* ({'demo' if self.settings.po_is_demo else 'live'})",
            parse_mode=ParseMode.MARKDOWN,
        )

    async def cmd_stats(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        user_id = await self._ensure_user(update)
        if user_id is None:
            return
        trades = self.tracker.list(user_id)
        if not trades:
            await update.message.reply_text("No trades yet.")
            return
        report = PerformanceAnalytics.compute([t.pnl for t in trades])
        st = self.risk.state_for(user_id)
        txt = (
            "*📊 Performance*\n"
            f"Trades: {report.count}  |  Wins: {report.wins}  |  Losses: {report.losses}\n"
            f"Win rate: *{format_pct(report.win_rate)}*\n"
            f"Total P&L: *{format_money(report.total_pnl)}*\n"
            f"Avg trade: {format_money(report.avg_pnl)}\n"
            f"Max drawdown: {format_money(report.max_drawdown)}\n"
            f"Sharpe (per trade): {report.sharpe}\n"
            f"Consec losses: {st.consecutive_losses}\n"
        )
        await update.message.reply_text(txt, parse_mode=ParseMode.MARKDOWN)

    async def cmd_status(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        user_id = await self._ensure_user(update)
        if user_id is None:
            return
        mode = "DEMO" if self.settings.po_is_demo else "LIVE"
        connected = self.po.connected
        txt = (
            "*⚙️ System status*\n"
            f"Mode: *{mode}*\n"
            f"Pocket Option: *{'connected' if connected else 'offline/synthetic'}*\n"
            f"LLM provider: {self.settings.llm_provider} ({self.settings.llm_model})\n"
            f"Agents: {len(self.coordinator.agents)}\n"
            f"Auto-trade: {'ON' if self._auto.get(user_id) else 'OFF'}\n"
        )
        await update.message.reply_text(txt, parse_mode=ParseMode.MARKDOWN)

    async def cmd_stop(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        user_id = await self._ensure_user(update)
        if user_id is None:
            return
        self._auto[user_id] = False
        st = self.risk.state_for(user_id)
        st.halted_today = True
        await update.message.reply_text(
            "🛑 *Emergency stop engaged.* Auto-trade disabled and trading halted for today.",
            parse_mode=ParseMode.MARKDOWN,
        )

    async def unknown(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if update.message:
            await update.message.reply_text(
                "Unknown command. Try /help."
            )

    # ----------------------- Callback queries ----------------------

    async def on_callback(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        query = update.callback_query
        if not query or not query.from_user:
            return
        await query.answer()
        user_id = await self._ensure_user(update)
        if user_id is None:
            return

        data = (query.data or "").strip()
        if data.startswith("execute:"):
            asset = data.split(":", 1)[1]
            signal = self._pending.get(user_id)
            if not signal or signal.asset != asset:
                await query.edit_message_text("Signal expired, please run /signal again.")
                return
            # Run execution in background; confirm to user first
            await query.edit_message_text(
                f"⏳ Executing *{signal.direction}* on *{signal.asset}*…",
                parse_mode=ParseMode.MARKDOWN,
            )
            await self._do_execute(update, user_id, signal)
        elif data == "cancel":
            self._pending.pop(user_id, None)
            await query.edit_message_text("Cancelled.")

    # ---------------------- Core execution -------------------------

    async def _do_execute(self, update: Update, user_id: int, signal: Signal) -> None:
        balance = self._balances.get(user_id, 1000.0)
        result = await self.order_manager.execute_signal(user_id, balance, signal)
        chat_id = update.effective_chat.id if update.effective_chat else None
        if chat_id is None:
            return
        if not result or not result.get("placed"):
            reason = (result or {}).get("reason", "unknown")
            await self.app.bot.send_message(
                chat_id=chat_id,
                text=f"❌ Trade rejected by risk manager: _{reason}_",
                parse_mode=ParseMode.MARKDOWN,
            )
            return
        ticket: TradeTicket = result["ticket"]
        await self.app.bot.send_message(
            chat_id=chat_id,
            text=(
                f"✅ *Trade placed*\n"
                f"ID: `{ticket.order_id[:8]}`\n"
                f"{ticket.direction} {ticket.asset} @ {ticket.entry_price:.5f}\n"
                f"Amount: {format_money(ticket.amount)}  "
                f"Payout: {format_pct(ticket.payout)}  "
                f"Expiry: {ticket.expiry_seconds}s"
            ),
            parse_mode=ParseMode.MARKDOWN,
        )

    async def _on_trade_closed(self, outcome: TradeOutcome, ticket: TradeTicket) -> None:
        """Invoked when OrderManager reports a trade has resolved."""
        # Look up the user who placed this trade from our in-memory mapping.
        # For simplicity we query the DB.
        async with self.db.session() as session:
            from sqlalchemy import select
            from ..database.models import Trade as TradeModel

            res = await session.execute(
                select(TradeModel).where(TradeModel.external_order_id == ticket.order_id)
            )
            trade = res.scalar_one_or_none()
            if not trade:
                return
            user_row = await session.get(__import__(
                "src.database.models", fromlist=["User"]).User, trade.user_id)
            if not user_row:
                return
            telegram_id = user_row.telegram_id

        # Update in-memory balance
        self._balances[trade.user_id] = self._balances.get(trade.user_id, 0.0) + outcome.pnl
        self.tracker.record(
            trade.user_id,
            TradeSnapshot(
                asset=ticket.asset,
                direction=ticket.direction,
                amount=ticket.amount,
                pnl=outcome.pnl,
                result=outcome.result,
            ),
        )

        emoji = "🟢" if outcome.result == "WIN" else "🔴"
        msg = (
            f"{emoji} *Trade closed* — {outcome.result}\n"
            f"{ticket.direction} {ticket.asset}\n"
            f"Entry: {ticket.entry_price:.5f}  Exit: {outcome.exit_price:.5f}\n"
            f"P&L: *{format_money(outcome.pnl)}*\n"
            f"Balance: *{format_money(self._balances[trade.user_id])}*"
        )
        try:
            await self.app.bot.send_message(
                chat_id=telegram_id, text=msg, parse_mode=ParseMode.MARKDOWN
            )
        except Exception as exc:  # pragma: no cover
            log.warning("Could not notify user {}: {}", telegram_id, exc)

    # ------------------------- Rendering ---------------------------

    def _render_signal(self, signal: Signal) -> str:
        emoji = (
            "🟢" if signal.direction == "CALL"
            else "🔴" if signal.direction == "PUT"
            else "⚪"
        )
        header = f"{emoji} *{signal.direction}* on *{signal.asset}* ({signal.timeframe})"
        votes_lines = "\n".join(
            f"  • `{v.agent:<9}` {v.direction:<4} {v.confidence:.2f} — {v.reasoning[:80]}"
            for v in signal.votes
        )
        return (
            f"{header}\n"
            f"Confidence: *{format_pct(signal.confidence)}*\n"
            f"Regime: {signal.regime or 'unknown'} | Strategy: {signal.strategy or '-'}\n"
            f"Expiry: {signal.expiry_seconds}s | Price: {signal.price_at_signal:.5f}\n\n"
            f"*Agent votes:*\n{votes_lines or '  (no votes)'}\n\n"
            f"_{signal.reasoning}_"
        )

    def _signal_keyboard(self, signal: Signal) -> Optional[InlineKeyboardMarkup]:
        if signal.direction == "HOLD":
            return None
        return InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(
                        text=f"✅ Execute {signal.direction}",
                        callback_data=f"execute:{signal.asset}",
                    ),
                    InlineKeyboardButton(text="❌ Cancel", callback_data="cancel"),
                ]
            ]
        )

    def _parse_asset(self, args: Optional[List[str]]) -> str:
        if not args:
            return DEFAULT_ASSETS[0]
        asset = normalize_asset(args[0])
        if not is_valid_asset(asset):
            return DEFAULT_ASSETS[0]
        return asset

    # ------------------------ Lifecycle ----------------------------

    async def run(self) -> None:
        await self.app.initialize()
        await self.app.start()
        await self.app.updater.start_polling(allowed_updates=Update.ALL_TYPES)
        log.info("Telegram bot is running. Press Ctrl+C to stop.")
        try:
            # Sleep forever
            while True:
                await asyncio.sleep(3600)
        finally:
            await self.app.updater.stop()
            await self.app.stop()
            await self.app.shutdown()
