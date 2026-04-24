"""Initial schema.

Revision ID: 0001_initial
Revises:
Create Date: 2026-04-24

"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("telegram_id", sa.BigInteger(), nullable=False, unique=True, index=True),
        sa.Column("username", sa.String(length=255), nullable=True),
        sa.Column("first_name", sa.String(length=255), nullable=True),
        sa.Column("last_name", sa.String(length=255), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true()),
        sa.Column("is_admin", sa.Boolean(), server_default=sa.false()),
        sa.Column("auto_trade_enabled", sa.Boolean(), server_default=sa.false()),
        sa.Column("risk_per_trade", sa.Float(), server_default="0.02"),
        sa.Column("balance", sa.Float(), server_default="1000.0"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )

    op.create_table(
        "signals",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True, index=True),
        sa.Column("asset", sa.String(length=32), nullable=False, index=True),
        sa.Column("timeframe", sa.String(length=8), nullable=False),
        sa.Column("direction", sa.String(length=8), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("expiry_seconds", sa.Integer(), server_default="300"),
        sa.Column("regime", sa.String(length=32), nullable=True),
        sa.Column("strategy", sa.String(length=32), nullable=True),
        sa.Column("agents_breakdown", sa.JSON(), nullable=True),
        sa.Column("reasoning", sa.Text(), nullable=True),
        sa.Column("price_at_signal", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, index=True),
    )

    op.create_table(
        "trades",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False, index=True),
        sa.Column("signal_id", sa.Integer(), sa.ForeignKey("signals.id"), nullable=True, unique=True),
        sa.Column("asset", sa.String(length=32), nullable=False),
        sa.Column("direction", sa.String(length=8), nullable=False),
        sa.Column("amount", sa.Float(), nullable=False),
        sa.Column("expiry_seconds", sa.Integer(), server_default="300"),
        sa.Column("payout", sa.Float(), server_default="0.80"),
        sa.Column("entry_price", sa.Float(), nullable=True),
        sa.Column("exit_price", sa.Float(), nullable=True),
        sa.Column("pnl", sa.Float(), server_default="0.0"),
        sa.Column("result", sa.String(length=16), server_default="PENDING"),
        sa.Column("external_order_id", sa.String(length=128), nullable=True),
        sa.Column("is_demo", sa.Boolean(), server_default=sa.true()),
        sa.Column("opened_at", sa.DateTime(), nullable=False),
        sa.Column("closed_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index(
        "ix_trades_user_created", "trades", ["user_id", "created_at"]
    )

    op.create_table(
        "candles",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("asset", sa.String(length=32), nullable=False),
        sa.Column("timeframe", sa.String(length=8), nullable=False),
        sa.Column("timestamp", sa.DateTime(), nullable=False),
        sa.Column("open", sa.Float()),
        sa.Column("high", sa.Float()),
        sa.Column("low", sa.Float()),
        sa.Column("close", sa.Float()),
        sa.Column("volume", sa.Float(), server_default="0.0"),
    )
    op.create_index(
        "ix_candles_asset_tf_time", "candles", ["asset", "timeframe", "timestamp"]
    )

    op.create_table(
        "risk_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("severity", sa.String(length=16), server_default="INFO"),
        sa.Column("message", sa.Text()),
        sa.Column("payload", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )

    op.create_table(
        "performance_metrics",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("period", sa.String(length=16), server_default="daily"),
        sa.Column("period_start", sa.DateTime(), nullable=False),
        sa.Column("trades_total", sa.Integer(), server_default="0"),
        sa.Column("trades_won", sa.Integer(), server_default="0"),
        sa.Column("trades_lost", sa.Integer(), server_default="0"),
        sa.Column("win_rate", sa.Float(), server_default="0.0"),
        sa.Column("total_pnl", sa.Float(), server_default="0.0"),
        sa.Column("max_drawdown", sa.Float(), server_default="0.0"),
        sa.Column("sharpe_ratio", sa.Float(), server_default="0.0"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("performance_metrics")
    op.drop_table("risk_events")
    op.drop_index("ix_candles_asset_tf_time", table_name="candles")
    op.drop_table("candles")
    op.drop_index("ix_trades_user_created", table_name="trades")
    op.drop_table("trades")
    op.drop_table("signals")
    op.drop_table("users")
