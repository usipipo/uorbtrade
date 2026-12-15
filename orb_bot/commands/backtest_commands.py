"""
Backtest commands for uorbtrade CLI.

Supports single-file backtest (--csv) and multi-pair backtest (--all-pairs)
which iterates over every pair in exchange.pair_whitelist, runs the ORB
backtest for each pair's own historical CSV, and prints a consolidated
summary — mirroring freqtrade's `freqtrade backtest` behaviour.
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


def _pair_csv_path(pair: str, datadir: str = "user_data/data") -> Path:
    """Convierte un par 'BASE/QUOTE:SETTLE' en la ruta de su CSV de datos."""
    safe = pair.replace("/", "_").replace(":", "_")
    return Path(datadir) / f"{safe}_5m.csv"


def _run_single_pair_backtest(
    pair: str, candles, cfg: dict, output_dir: str, datadir: str,
) -> dict | None:
    """Ejecuta backtest para un par y guarda sus resultados. Retorna métricas o None."""
    try:
        trades, metrics = run_backtest(candles, cfg)
        safe = pair.replace("/", "_").replace(":", "_")
        pair_outdir = Path(output_dir) / safe
        save_backtest(trades, metrics, str(pair_outdir))
        save_trade_reports(trades, str(pair_outdir))

        # Persistir trades en SQLite (usa pair como timestamp proxy)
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

        return {
            "pair": pair,
            "trades": int(metrics["total_trades"]),
            "wins": int(metrics["wins"]),
            "losses": int(metrics["losses"]),
            "win_rate": float(metrics["win_rate_pct"]),
            "return_pct": float(metrics["return_pct"]),
            "net_pnl": float(metrics["net_pnl"]),
            "max_dd": float(metrics["max_drawdown_pct"]),
            "profit_factor": float(metrics["profit_factor"]) if metrics["profit_factor"] is not None else 0.0,
        }
    except Exception as e:
        logger.error(f"Backtest falló para {pair}: {e}")
        return None


def start_backtest(args: dict[str, Any]) -> None:
    """Run event-driven ORB backtest."""
    config_path = args.get("config", "user_data/config/config.yaml")
    if isinstance(config_path, list):
        config_path = config_path[0]

    cfg = load_config(config_path)
    datadir = str(Path(args.get("datadir", "user_data/data")))
    output_dir = args.get("exportdirectory", cfg.backtest["output_dir"])

    # --- Modo multi-par (estilo freqtrade): backtest de todos los pares del whitelist ---
    if args.get("all_pairs"):
        pairs = cfg.exchange.get("pair_whitelist", [])
        if not pairs:
            raise RuntimeError("exchange.pair_whitelist está vacío en config.yaml")

        print(f"\n{'='*60}")
        print(f"BACKTEST MULTI-PAR — {len(pairs)} pares de exchange.pair_whitelist")
        print(f"{'='*60}")

        resultados = []
        for pair in pairs:
            csv_path = _pair_csv_path(pair, datadir)
            if not csv_path.exists():
                print(f"\n{'='*60}\n⚠️  Saltando {pair}: CSV no encontrado en {csv_path}")
                continue

            print(f"\n{'='*60}\nProcesando {pair} → {csv_path}")
            candles = load_csv(str(csv_path))
            res = _run_single_pair_backtest(pair, candles, cfg.raw, output_dir, datadir)
            if res:
                resultados.append(res)
                print(f"  → {res['trades']} trades, WR={res['win_rate']:.2f}%, "
                      f"Ret={res['return_pct']:.2f}%, PnL={res['net_pnl']:.2f} USDC, DD={res['max_dd']:.2f}%")

        # Resumen consolidado
        print(f"\n{'='*60}")
        print("RESUMEN CONSOLIDADO — BACKTEST TODOS LOS PARES")
        print(f"{'='*60}")
        total_trades = sum(r["trades"] for r in resultados)
        total_wins = sum(r["wins"] for r in resultados)
        total_losses = sum(r["losses"] for r in resultados)
        total_pnl = sum(r["net_pnl"] for r in resultados)
        print(f"Pares procesados: {len(resultados)}/{len(pairs)}")
        print(f"Trades totales ejecutados: {total_trades}")
        print(f"Wins: {total_wins}, Losses: {total_losses}")
        print(f"Win rate global: {total_wins/total_trades*100:.2f}%" if total_trades else "N/A")
        print(f"PnL neto total: {total_pnl:.2f} USDC")
        print(f"{'Par':<24} {'Trades':>7} {'WR%':>7} {'Ret%':>8} {'PnL':>11} {'DD%':>7} {'PF':>6}")
        for r in resultados:
            print(f"{r['pair']:<24} {r['trades']:>7} {r['win_rate']:>6.1f} {r['return_pct']:>7.2f} "
                  f"{r['net_pnl']:>10.2f} {r['max_dd']:>6.2f} {r['profit_factor']:>5.2f}")
        return

    # --- Modo single-file (original) ---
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