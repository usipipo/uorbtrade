"""
Backtest commands for uorbtrade CLI.
"""

import json
import logging
from pathlib import Path
from typing import Any

from orb_bot.config import load_config
from orb_bot.data import load_csv
from orb_bot.bot.backtest import run_backtest, save_backtest
from orb_bot.report import save_trade_reports
from orb_bot.store import save_trade, save_run, save_report
from orb_bot.report import _period_report

logger = logging.getLogger(__name__)


def start_backtest(args: dict[str, Any]) -> None:
    """Run event-driven ORB backtest."""
    config_path = args.get("config", "user_data/config/config.yaml")
    if isinstance(config_path, list):
        config_path = config_path[0]

    cfg = load_config(config_path)

    # Get CSV path - use or to handle None values
    csv_path = args.get("csv") or cfg.backtest["csv_path"]

    # Load candles
    candles = load_csv(csv_path)

    # Run backtest
    trades, metrics = run_backtest(candles, cfg.raw)

    # Save results
    output_dir = args.get("exportdirectory", cfg.backtest["output_dir"])
    save_backtest(trades, metrics, output_dir)
    save_trade_reports(trades, output_dir)

    # Persist to SQLite
    save_run(metrics)
    for _, row in trades.iterrows():
        save_trade({
            "exit_time_utc": str(row.get("exit_time_utc", "")),
            "side": str(row.get("side", "")),
            "entry": float(row.get("entry", 0)),
            "exit": float(row.get("exit", 0)),
            "net_pnl_usdc": float(row.get("net_pnl_usdc", 0)),
            "gross_pnl_usdc": float(row.get("gross_pnl_usdc", 0)),
            "fees_usdc": float(row.get("fees_usdc", 0)),
            "quantity_btc": float(row.get("quantity_btc", 0)),
            "notional_usdc": float(row.get("notional_usdc", 0)),
            "margin_estimate_usdc": float(row.get("margin_estimate_usdc", 0)),
            "risk_budget_usdc": float(row.get("risk_budget_usdc", 0)),
            "estimated_initial_risk_usdc": float(row.get("estimated_initial_risk_usdc", 0)),
            "exit_reason": str(row.get("exit_reason", "")),
            "equity_after": float(row.get("equity_after", 0)),
            "timestamp": str(row.get("timestamp", "")),
        })

    # Persist report rows to SQLite
    for freq, name in (("D", "daily"), ("W", "weekly"), ("M", "monthly")):
        report_df = _period_report(trades, freq)
        rows = report_df.to_dict(orient="records")
        save_report(rows, freq)

    # Print metrics
    print(json.dumps(metrics, indent=2))
    print(f"Results saved to {output_dir}/")

    # Export if requested
    if args.get("export"):
        export_file = args.get("exportfilename")
        if export_file:
            export_path = Path(args.get("exportdirectory", output_dir)) / export_file
        else:
            export_path = Path(output_dir) / "backtest_result.json"
        with open(export_path, "w") as f:
            json.dump({"trades": trades.to_dict(orient="records"), "metrics": metrics}, f, indent=2)
        logger.info(f"Exported results to {export_path}")