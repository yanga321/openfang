"""Observability subsystem: metrics, tracing hooks, and structured events."""

from .metrics import (  # noqa: F401
    record_signal,
    record_trade_open,
    record_trade_close,
    record_risk_block,
    record_agent_latency,
    render,
)
