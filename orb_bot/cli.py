from __future__ import annotations
import argparse
import json
from pathlib import Path
from .config import load_config
from .data import load_csv, fetch_historical_ohlcv, save_csv
from .backtest import run_backtest, save_backtest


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
        print(json.dumps(metrics, indent=2))
        print(f"Results saved to {cfg.backtest['output_dir']}/")


if __name__ == "__main__":
    main()
