from __future__ import annotations

from pathlib import Path

import pandas as pd


def _period_report(trades: pd.DataFrame, freq: str) -> pd.DataFrame:
    t = trades.copy()
    # Convert to naive datetime to avoid UserWarning about dropping tz info
    t["period"] = pd.to_datetime(t["exit_time_utc"], utc=True).dt.tz_localize(None).dt.to_period(freq).astype(str)
    grouped = t.groupby("period", sort=True)["net_pnl_usdc"]
    wins = t[t["net_pnl_usdc"] > 0].groupby("period").size()
    out = pd.DataFrame({
        "trades": grouped.size(),
        "net_pnl_usdc": grouped.sum(),
        "wins": wins.reindex(grouped.size().index, fill_value=0),
    })
    out["win_rate_pct"] = (out["wins"] / out["trades"] * 100).round(2)
    out = out.reset_index()[["period", "trades", "net_pnl_usdc", "win_rate_pct", "wins"]]
    out["net_pnl_usdc"] = out["net_pnl_usdc"].round(2)
    return out


def save_trade_reports(trades: pd.DataFrame, output_dir: str) -> None:
    """Write daily/weekly/monthly trade PnL reports as CSV files."""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    for freq, name in (("D", "daily_report.csv"), ("W", "weekly_report.csv"), ("M", "monthly_report.csv")):
        _period_report(trades, freq).to_csv(out / name, index=False)
