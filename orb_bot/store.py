from __future__ import annotations

import sqlite3
import json
from pathlib import Path
from datetime import datetime


def _get_conn(db_path: str = "user_data/data/uorbtrade.db") -> sqlite3.Connection:
    """Get or create the SQLite connection and initialize tables."""
    p = Path(db_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(p))
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS trades ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "exit_time_utc TEXT, "
        "side TEXT, "
        "entry_price REAL, "
        "exit_price REAL, "
        "net_pnl_usdc REAL, "
        "gross_pnl_usdc REAL, "
        "fees_usdc REAL, "
        "quantity_btc REAL, "
        "notional_usdc REAL, "
        "margin_estimate_usdc REAL, "
        "risk_budget_usdc REAL, "
        "estimated_initial_risk_usdc REAL, "
        "exit_reason TEXT, "
        "equity_after REAL, "
        "timestamp TEXT)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS backtest_runs ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "run_date TEXT, "
        "initial_equity REAL, "
        "final_equity REAL, "
        "net_pnl REAL, "
        "return_pct REAL, "
        "total_trades INTEGER, "
        "win_rate_pct REAL, "
        "profit_factor REAL, "
        "max_drawdown_pct REAL, "
        "average_net_pnl REAL)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS trade_reports ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "run_date TEXT, "
        "freq TEXT, "
        "period TEXT, "
        "trades INTEGER, "
        "net_pnl_usdc REAL, "
        "win_rate_pct REAL, "
        "wins INTEGER)"
    )
    conn.commit()
    return conn


def save_trade(trade: dict, db_path: str = "user_data/data/uorbtrade.db") -> None:
    """Persist a single trade dict into the SQLite trades table."""
    conn = _get_conn(db_path)
    conn.execute(
        "INSERT INTO trades "
        "(exit_time_utc, side, entry_price, exit_price, net_pnl_usdc, "
         "gross_pnl_usdc, fees_usdc, quantity_btc, notional_usdc, "
         "margin_estimate_usdc, risk_budget_usdc, estimated_initial_risk_usdc, "
         "exit_reason, equity_after, timestamp) "
        "VALUES "
        "(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            trade.get("exit_time_utc"),
            trade.get("side"),
            trade.get("entry"),
            trade.get("exit"),
            trade.get("net_pnl_usdc"),
            trade.get("gross_pnl_usdc"),
            trade.get("fees_usdc"),
            trade.get("quantity_btc"),
            trade.get("notional_usdc"),
            trade.get("margin_estimate_usdc"),
            trade.get("risk_budget_usdc"),
            trade.get("estimated_initial_risk_usdc"),
            trade.get("exit_reason"),
            trade.get("equity_after"),
            trade.get("timestamp"),
        ),
    )
    conn.commit()
    conn.close()


def save_run(metrics: dict, db_path: str = "user_data/data/uorbtrade.db") -> None:
    """Persist a backtest run's aggregated metrics into backtest_runs table."""
    conn = _get_conn(db_path)
    run_date = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    conn.execute(
        "INSERT INTO backtest_runs "
        "(run_date, initial_equity, final_equity, net_pnl, return_pct, "
         "total_trades, win_rate_pct, profit_factor, max_drawdown_pct, average_net_pnl) "
        "VALUES "
        "(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            run_date,
            metrics.get("initial_equity"),
            metrics.get("final_equity"),
            metrics.get("net_pnl"),
            metrics.get("return_pct"),
            metrics.get("total_trades"),
            metrics.get("win_rate_pct"),
            metrics.get("profit_factor"),
            metrics.get("max_drawdown_pct"),
            metrics.get("average_net_pnl"),
        ),
    )
    conn.commit()
    conn.close()


def save_report(rows: list[dict], freq: str, db_path: str = "user_data/data/uorbtrade.db") -> None:
    """Persist report rows (daily/weekly/monthly) into the trade_reports table."""
    if not rows:
        return
    conn = _get_conn(db_path)
    run_date = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    for row in rows:
        period_val = row.get("period", "")
        conn.execute(
            "INSERT INTO trade_reports "
            "(run_date, freq, period, trades, net_pnl_usdc, win_rate_pct, wins) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                run_date,
                freq,
                period_val,
                int(row.get("trades", 0)),
                float(row.get("net_pnl_usdc", 0)),
                float(row.get("win_rate_pct", 0)),
                int(row.get("wins", 0)),
            ),
        )
    conn.commit()
    conn.close()


def get_performance_summary(db_path: str = "user_data/data/uorbtrade.db") -> str:
    """Generate a performance summary view from the SQLite trades table.

    Returns a formatted string listing trades sorted by net_pnl_usdc descending,
    showing entry price, exit price, PnL in USDC, percentage return, and side.
    """
    conn = sqlite3.connect(db_path)
    rows = conn.execute(
        """
        SELECT
            side,
            entry_price,
            exit_price,
            net_pnl_usdc,
            timestamp
        FROM trades
        WHERE net_pnl_usdc != 0
        ORDER BY net_pnl_usdc DESC
        """
    ).fetchall()
    conn.close()

    if not rows:
        return "No trade data found in database."

    # Format: side | entry | exit | PnL | % | timestamp
    lines = []
    for side, entry_price, exit_price, net_pnl, timestamp in rows:
        pnl_str = f"{net_pnl:.3f} USDC"
        pct = (net_pnl / float(entry_price)) * 100 if float(entry_price) != 0 else 0
        pct_str = f"{pct:.2f}%"
        side_str = "long" if side == "long" else "short"
        # Format timestamp to show just time portion
        ts_part = timestamp.split(" ")[1] if " " in timestamp else timestamp
        lines.append(f"{side_str} | {float(entry_price):.2f} | {float(exit_price):.2f} | {pnl_str} | {pct_str} | {ts_part}")

    return "\n".join(lines)


def get_period_report(freq: str, db_path: str = "user_data/data/uorbtrade.db") -> str:
    """Get a formatted period report (daily/weekly/monthly) from SQLite.

    Args:
        freq: "D" for daily, "W" for weekly, "M" for monthly
        db_path: Path to SQLite database

    Returns:
        Formatted string with the report
    """
    freq_map = {"D": "daily", "W": "weekly", "M": "monthly"}
    freq_label = freq_map.get(freq, freq)

    conn = sqlite3.connect(db_path)
    rows = conn.execute(
        """
        SELECT period, trades, net_pnl_usdc, win_rate_pct, wins
        FROM trade_reports
        WHERE freq = ?
        ORDER BY period DESC
        """,
        (freq,),
    ).fetchall()
    conn.close()

    if not rows:
        return f"No {freq_label} report data found in database."

    lines = [f"📊 *ORB {freq_label.capitalize()} Report*"]
    lines.append("")
    for period, trades, net_pnl, win_rate, wins in rows:
        pnl_str = f"{net_pnl:.2f} USDC"
        lines.append(
            f"`{period}` | Trades: {trades} | PnL: {pnl_str} | "
            f"Win Rate: {win_rate:.1f}% | Wins: {wins}"
        )

    return "\n".join(lines)