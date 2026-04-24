"""Project Omega — application entry point.

Usage:
    python -m src.main

The entry point wires together:
    * Settings + logging
    * Database (SQLite by default)
    * Pocket Option client (offline synthetic mode if no SSID)
    * Master Coordinator (agents + ensemble)
    * Risk Manager
    * Order Manager
    * Telegram bot front-end

All heavy components lazy-initialise their dependencies so the process
remains lightweight on startup.
"""

from __future__ import annotations

import asyncio
import signal as signal_mod
import sys
from typing import Optional

from .agents.coordinator import MasterCoordinator
from .api.pocket_option import PocketOptionClient
from .api.telegram_bot import TelegramTradingBot
from .config import get_settings
from .database import get_database
from .execution.order_manager import OrderManager
from .execution.trade_tracker import TradeTracker
from .risk.limits import RiskLimits
from .risk.manager import RiskManager
from .utils import configure_logging, get_logger


async def _bootstrap() -> Optional[TelegramTradingBot]:
    configure_logging()
    log = get_logger("main")
    settings = get_settings()

    if not settings.telegram_bot_token:
        log.error(
            "TELEGRAM_BOT_TOKEN is not set. Copy .env.example to .env and fill it in."
        )
        return None

    # Database
    db = get_database()
    await db.create_all()
    log.info("Database ready at {}", settings.database_url)

    # Pocket Option client (offline/synthetic if no SSID)
    po = PocketOptionClient()
    await po.connect()

    # Coordinator
    coordinator = MasterCoordinator(market_data=po)

    # Risk management
    risk_limits = RiskLimits(
        max_risk_per_trade=settings.max_risk_per_trade,
        daily_loss_limit=settings.daily_loss_limit,
        max_drawdown=settings.max_drawdown,
        max_consecutive_losses=settings.max_consecutive_losses,
        min_payout=settings.min_payout,
        min_confidence=settings.min_confidence_to_trade,
    )
    risk = RiskManager(limits=risk_limits)

    # Order manager
    order_manager = OrderManager(po_client=po, db=db, risk=risk)

    tracker = TradeTracker()

    bot = TelegramTradingBot(
        token=settings.telegram_bot_token,
        coordinator=coordinator,
        po_client=po,
        db=db,
        risk=risk,
        order_manager=order_manager,
        tracker=tracker,
    )
    log.info("Project Omega bootstrapped successfully.")
    return bot


async def _run() -> None:
    bot = await _bootstrap()
    if bot is None:
        return

    stop_event = asyncio.Event()

    def _sigterm(*_):
        stop_event.set()

    try:
        signal_mod.signal(signal_mod.SIGTERM, _sigterm)
        signal_mod.signal(signal_mod.SIGINT, _sigterm)
    except (ValueError, AttributeError):  # pragma: no cover (e.g. on Windows)
        pass

    run_task = asyncio.create_task(bot.run())
    stop_task = asyncio.create_task(stop_event.wait())
    done, pending = await asyncio.wait(
        {run_task, stop_task}, return_when=asyncio.FIRST_COMPLETED
    )
    for t in pending:
        t.cancel()


def main() -> None:
    try:
        asyncio.run(_run())
    except KeyboardInterrupt:
        sys.exit(0)


if __name__ == "__main__":
    main()
