"""Performance report generation utilities.

Given a :class:`BacktestReport` we render:

* A Markdown executive summary suitable for Telegram/Slack posting.
* An HTML equity-curve + per-strategy table for offline review.
* A machine-readable JSON artefact for CI dashboards.

No heavy dependencies: we use the Python standard library only so the
reports can be produced from any environment (dev, CI, prod).
"""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Iterable

from .backtester import BacktestReport


def render_markdown(report: BacktestReport, title: str = "Omega Backtest Report") -> str:
    s = report.to_dict()
    by_strat = report.by_strategy()
    lines = [
        f"# {title}",
        "",
        "## Summary",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Trades | {s['trades']} |",
        f"| Win rate | {s['win_rate']:.2%} |",
        f"| PnL | ${s['pnl']:.2f} |",
        f"| Ending balance | ${s['ending_balance']:.2f} |",
        f"| Sharpe | {s['sharpe']:.3f} |",
        f"| Sortino | {s['sortino']:.3f} |",
        f"| Max drawdown | {s['max_drawdown']:.2%} |",
        f"| Longest loss streak | {s['longest_loss_streak']} |",
        "",
    ]
    if by_strat:
        lines += ["## Strategy breakdown", "", "| Strategy | Trades | Win rate | PnL |", "| --- | --- | --- | --- |"]
        for strat, payload in by_strat.items():
            lines.append(
                f"| {strat} | {int(payload['trades'])} | "
                f"{payload['win_rate']:.2%} | ${payload['pnl']:.2f} |"
            )
        lines.append("")
    return "\n".join(lines)


def render_html(report: BacktestReport, title: str = "Omega Backtest Report") -> str:
    s = report.to_dict()
    # Build an ASCII-art equity curve approximation via inline SVG.
    equity = [report.starting_balance]
    for trade in report.trades:
        equity.append(equity[-1] + trade.pnl)
    max_y = max(equity) if equity else 1
    min_y = min(equity) if equity else 0
    width = max(600, len(equity) * 2)
    height = 200
    svg_points: list[str] = []
    for i, y in enumerate(equity):
        x = (i / max(len(equity) - 1, 1)) * width
        y_pos = height - ((y - min_y) / max(max_y - min_y, 1e-9)) * height
        svg_points.append(f"{x:.1f},{y_pos:.1f}")
    polyline = " ".join(svg_points)

    rows = "".join(
        f"<tr><td>{html.escape(k)}</td><td>{html.escape(str(v))}</td></tr>"
        for k, v in s.items()
    )
    strat_rows = "".join(
        f"<tr><td>{html.escape(name)}</td>"
        f"<td>{int(d['trades'])}</td>"
        f"<td>{d['win_rate']:.2%}</td>"
        f"<td>${d['pnl']:.2f}</td></tr>"
        for name, d in report.by_strategy().items()
    )
    strat_block = (
        f"<h2>Strategy breakdown</h2><table>"
        f"<thead><tr><th>Strategy</th><th>Trades</th><th>Win rate</th><th>PnL</th></tr></thead>"
        f"<tbody>{strat_rows}</tbody></table>"
        if strat_rows else ""
    )

    return f"""<!doctype html>
<html lang='en'>
<head>
  <meta charset='utf-8'/>
  <title>{html.escape(title)}</title>
  <style>
    body {{ font-family: system-ui, -apple-system, sans-serif; margin: 2rem; color: #111; }}
    table {{ border-collapse: collapse; margin-bottom: 1.5rem; }}
    th, td {{ border: 1px solid #ddd; padding: 0.35rem 0.75rem; text-align: left; }}
    th {{ background: #f7f7f7; }}
    svg {{ background: #fafafa; border: 1px solid #eee; }}
  </style>
</head>
<body>
  <h1>{html.escape(title)}</h1>
  <h2>Summary</h2>
  <table><tbody>{rows}</tbody></table>
  <h2>Equity curve</h2>
  <svg viewBox='0 0 {width} {height}' width='{width}' height='{height}'>
    <polyline fill='none' stroke='#1e88e5' stroke-width='2' points='{polyline}'/>
  </svg>
  {strat_block}
</body>
</html>
"""


def save_reports(report: BacktestReport, out_dir: Path, name: str = "backtest") -> Iterable[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    md_path = out_dir / f"{name}.md"
    html_path = out_dir / f"{name}.html"
    json_path = out_dir / f"{name}.json"
    md_path.write_text(render_markdown(report), encoding="utf-8")
    html_path.write_text(render_html(report), encoding="utf-8")
    json_path.write_text(json.dumps(report.to_dict(), indent=2), encoding="utf-8")
    return [md_path, html_path, json_path]
