from __future__ import annotations
import argparse
import json
from pathlib import Path
from orb_bot.config import load_config
from orb_bot.data import load_csv, fetch_historical_ohlcv, save_csv
from orb_bot.bot.backtest import run_backtest, save_backtest
from orb_bot.report import save_trade_reports
from orb_bot.store import save_trade, save_run, save_report


def main():
    parser = argparse.ArgumentParser(description="BTC Hyperliquid ORB research bot")
    sub = parser.add_subparsers(dest="command", required=True)

    dl = sub.add_parser("download", help="Download historical OHLCV")
    dl.add_argument("--since", required=True, help="ISO date, e.g. 2025-01-01T00:00:00Z")
    dl.add_argument("--until", default=None, help="ISO date, optional")
    dl.add_argument("--output", default=None)

    bt = sub.add_parser("backtest", help="Run event-driven ORB backtest")
    bt.add_argument("--csv", default=None)

    args = parser.parse_args()
    cfg = load_config()

    if args.command == "download":
        df = fetch_historical_ohlcv(
            cfg.exchange["id"], cfg.exchange["symbol"], cfg.exchange["timeframe"],
            args.since, args.until, testnet=cfg.exchange["testnet"]
        )
        output = args.output or cfg.backtest["csv_path"]
        save_csv(df, output)
        print(f"Saved {len(df)} candles to {output}")
        return

    if args.command == "backtest":
        path = args.csv or cfg.backtest["csv_path"]
        candles = load_csv(path)
        trades, metrics = run_backtest(candles, cfg.raw)
        save_backtest(trades, metrics, cfg.backtest["output_dir"])
        save_trade_reports(trades, cfg.backtest["output_dir"])
        # Persist to SQLite
        save_run(metrics)
        # Persist each trade row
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
        from orb_bot.report import _period_report
        for freq, name in (("D", "daily"), ("W", "weekly"), ("M", "monthly")):
            report_df = _period_report(trades, freq)
            rows = report_df.to_dict(orient="records")
            save_report(rows, freq)
        print(json.dumps(metrics, indent=2))
        print(f"Results saved to {cfg.backtest['output_dir']}/")


if __name__ == "__main__":
    main()
