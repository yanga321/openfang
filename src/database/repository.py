"""Async data access layer for Project Omega.

Uses SQLAlchemy 2.0 async sessions. The default URL is SQLite via
`aiosqlite` so the bot works with zero external dependencies; swap the
URL to `postgresql+asyncpg://...` for production (TimescaleDB).
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Optional, Sequence

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from ..config import get_settings
from ..utils import get_logger
from .models import Base, PerformanceMetric, RiskEvent, Signal, Trade, User

log = get_logger("database")


class DatabaseManager:
    """Owns the async engine and session factory."""

    def __init__(self, url: Optional[str] = None):
        self.settings = get_settings()
        self.url = url or self.settings.database_url
        self._ensure_sqlite_dir()
        self.engine: AsyncEngine = create_async_engine(
            self.url,
            echo=False,
            pool_pre_ping=True,
        )
        self.session_factory: async_sessionmaker[AsyncSession] = async_sessionmaker(
            self.engine, expire_on_commit=False
        )

    def _ensure_sqlite_dir(self) -> None:
        """Make sure the parent directory of a local SQLite file exists."""
        if self.url.startswith("sqlite"):
            # Extract path after the last `:///`
            path_part = self.url.split(":///", 1)[-1]
            # Strip any query-string
            path_part = path_part.split("?", 1)[0]
            if path_part and path_part != ":memory:":
                p = Path(path_part)
                if p.parent and not p.parent.exists():
                    p.parent.mkdir(parents=True, exist_ok=True)

    async def create_all(self) -> None:
        """Create all tables (dev convenience; use Alembic in production)."""
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        log.info("Database schema ensured")

    async def close(self) -> None:
        await self.engine.dispose()

    def session(self) -> AsyncSession:
        return self.session_factory()


_db: Optional[DatabaseManager] = None


def get_database() -> DatabaseManager:
    """Singleton accessor for the database manager."""
    global _db
    if _db is None:
        _db = DatabaseManager()
    return _db


# ============================================================
# Repositories
# ============================================================


class UserRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_telegram_id(self, telegram_id: int) -> Optional[User]:
        res = await self.session.execute(
            select(User).where(User.telegram_id == telegram_id)
        )
        return res.scalar_one_or_none()

    async def get_or_create(
        self,
        telegram_id: int,
        username: Optional[str] = None,
        first_name: Optional[str] = None,
        last_name: Optional[str] = None,
        is_admin: bool = False,
    ) -> User:
        user = await self.get_by_telegram_id(telegram_id)
        if user:
            return user
        user = User(
            telegram_id=telegram_id,
            username=username,
            first_name=first_name,
            last_name=last_name,
            is_admin=is_admin,
        )
        self.session.add(user)
        await self.session.commit()
        await self.session.refresh(user)
        return user

    async def set_auto_trade(self, user_id: int, enabled: bool) -> None:
        await self.session.execute(
            update(User).where(User.id == user_id).values(auto_trade_enabled=enabled)
        )
        await self.session.commit()

    async def set_risk_per_trade(self, user_id: int, risk: float) -> None:
        await self.session.execute(
            update(User).where(User.id == user_id).values(risk_per_trade=risk)
        )
        await self.session.commit()


class SignalRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, signal: Signal) -> Signal:
        self.session.add(signal)
        await self.session.commit()
        await self.session.refresh(signal)
        return signal

    async def get(self, signal_id: int) -> Optional[Signal]:
        return await self.session.get(Signal, signal_id)

    async def recent(self, limit: int = 20) -> Sequence[Signal]:
        res = await self.session.execute(
            select(Signal).order_by(Signal.created_at.desc()).limit(limit)
        )
        return res.scalars().all()


class TradeRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, trade: Trade) -> Trade:
        self.session.add(trade)
        await self.session.commit()
        await self.session.refresh(trade)
        return trade

    async def update_result(
        self,
        trade_id: int,
        result: str,
        pnl: float,
        exit_price: Optional[float] = None,
    ) -> None:
        values = {
            "result": result,
            "pnl": pnl,
            "closed_at": datetime.utcnow(),
        }
        if exit_price is not None:
            values["exit_price"] = exit_price
        await self.session.execute(
            update(Trade).where(Trade.id == trade_id).values(**values)
        )
        await self.session.commit()

    async def list_for_user(
        self, user_id: int, limit: int = 50
    ) -> Sequence[Trade]:
        res = await self.session.execute(
            select(Trade)
            .where(Trade.user_id == user_id)
            .order_by(Trade.created_at.desc())
            .limit(limit)
        )
        return res.scalars().all()

    async def recent_for_user(
        self, user_id: int, since: datetime
    ) -> List[Trade]:
        res = await self.session.execute(
            select(Trade)
            .where(Trade.user_id == user_id, Trade.created_at >= since)
            .order_by(Trade.created_at.desc())
        )
        return list(res.scalars().all())

    async def consecutive_losses(self, user_id: int) -> int:
        res = await self.session.execute(
            select(Trade)
            .where(Trade.user_id == user_id)
            .order_by(Trade.created_at.desc())
            .limit(20)
        )
        streak = 0
        for t in res.scalars().all():
            if t.result == "LOSS":
                streak += 1
            elif t.result in {"WIN", "CANCELLED"}:
                break
            else:  # PENDING
                continue
        return streak


class RiskEventRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def log(
        self,
        event_type: str,
        message: str,
        severity: str = "INFO",
        user_id: Optional[int] = None,
        payload: Optional[dict] = None,
    ) -> RiskEvent:
        evt = RiskEvent(
            user_id=user_id,
            event_type=event_type,
            severity=severity,
            message=message,
            payload=payload,
        )
        self.session.add(evt)
        await self.session.commit()
        await self.session.refresh(evt)
        return evt
