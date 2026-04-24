"""End-to-end sanity check for the reporting module."""

from __future__ import annotations

from pathlib import Path

from src.execution.backtester import BacktestReport, BacktestTrade
from src.execution.reporting import render_html, render_markdown, save_reports


def _fake_report() -> BacktestReport:
    report = BacktestReport(starting_balance=1000.0)
    for i in range(25):
        pnl = 8.0 if i % 3 else -10.0
        report.trades.append(
            BacktestTrade(
                index=i,
                asset="EURUSD_otc",
                direction="CALL" if i % 2 else "PUT",
                amount=20.0,
                entry_price=1.10,
                exit_price=1.10 + (0.001 if pnl > 0 else -0.001),
                pnl=pnl,
                strategy="MOMENTUM" if i % 2 else "MEAN_REVERSION",
                confidence=0.7,
            )
        )
    report.ending_balance = 1000.0 + report.pnl
    return report


def test_markdown_contains_summary():
    md = render_markdown(_fake_report())
    assert "# Omega Backtest Report" in md
    assert "Win rate" in md
    assert "MOMENTUM" in md


def test_html_contains_svg():
    h = render_html(_fake_report())
    assert "<svg" in h and "polyline" in h


def test_save_reports_writes_three_files(tmp_path: Path):
    paths = list(save_reports(_fake_report(), tmp_path, name="omega"))
    assert len(paths) == 3
    for p in paths:
        assert p.exists() and p.stat().st_size > 0
