from __future__ import annotations
from dataclasses import asdict
from pathlib import Path
import json
import os
from typing import Callable

import pandas as pd

from orb_bot.config import load_strategy
from orb_bot.risk import RiskConfig, build_position_plan


def _env_float(name: str, default: float) -> float:
    v = os.environ.get(name)
    return float(v) if v is not None else default


def find_signals(
    candles: pd.DataFrame,
    strategy_cfg: dict | None = None,
) -> pd.DataFrame:
    """
    Ejecutar señalado usando la estrategia pluggable.

    Args:
        candles: DataFrame OHLCV normalizado
        strategy_cfg: Diccionario con configuración de estrategia.
            Si None, se usa la sección 'strategy' del config global.

    Returns:
        DataFrame con columnas de señal añadidas
    """
    # Cargar función de estrategia y parámetros
    strat_func, strategy_params = load_strategy(
        strategy_cfg=strategy_cfg if strategy_cfg else None,
    )

    # Fusionar params: los del config pasan por encima de los defaults
    merged_params = {**strategy_params}

    # Ejecutar la función de señales compatibilidad con dos firmas:
    # 1) func(candles, **kwargs)  → build_orb_signals (orb empaquetado)
    # 2) func(candles, config_dict)  → orb_v1.build_signals (estrategia pluggable)
    try:
        # Intento 1: desempacar kwargs (estilo orb empaquetado)
        return strat_func(candles, **merged_params)
    except TypeError:
        # Intento 2: pasar dict como segundo argumento (estilo orb_v1)
        return strat_func(candles, merged_params)


def enter_trade(
    df: pd.DataFrame, i: int, row: pd.Series, side: str,
    risk_cfg: RiskConfig, equity: float, r: dict,
) -> tuple | None:
    entry_i = i + 1
    entry_bar = df.iloc[entry_i]
    raw_entry = float(entry_bar["open"])
    slip = float(r["slippage_bps"]) / 10000.0
    entry = raw_entry * (1 + slip if side == "long" else 1 - slip)

    plan = build_position_plan(
        side=side, entry=entry,
        orb_high=float(row["orb_high"]), orb_low=float(row["orb_low"]),
        equity=equity, config=risk_cfg,
    )
    if plan is None:
        return None
    return plan, entry, entry_i, entry_bar


def exit_trade(
    df: pd.DataFrame, entry_i: int, side: str, row: pd.Series,
    plan, entry_bar: pd.Series, entry: float, r: dict,
) -> dict:
    direction = 1 if side == "long" else -1
    exit_slip = float(r["slippage_bps"]) / 10000.0

    exit_i = None
    exit_price = None
    exit_reason = None

    # Include the entry candle: after the open fill, its remaining
    # OHLC range can hit SL/TP. If both hit in one candle, stop wins.
    for j in range(entry_i, len(df)):
        bar = df.iloc[j]
        # Do not carry beyond the current NY session.
        if bar["local_date"] != row["local_date"]:
            break

        o, h, l = float(bar["open"]), float(bar["high"]), float(bar["low"])

        # Gap on open: adverse gap triggers stop, favorable gap triggers target.
        if direction * (o - plan.stop) <= 0:
            exit_i, exit_price, exit_reason = j, o, "stop_gap"
            break
        if direction * (o - plan.target) >= 0:
            exit_i, exit_price, exit_reason = j, o, "target_gap"
            break

        # Intra-bar: adverse price hits stop, favorable price hits target.
        adverse_px = l if direction > 0 else h
        favorable_px = h if direction > 0 else l
        if direction * (adverse_px - plan.stop) <= 0:  # hit_sl
            exit_i, exit_price, exit_reason = j, plan.stop, "stop"
            break
        if direction * (favorable_px - plan.target) >= 0:  # hit_tp
            exit_i, exit_price, exit_reason = j, plan.target, "target"
            break

    if exit_i is None:
        # Strategy is intraday. If neither level was reached, flatten
        # at the final close of that New York session.
        same_day = df.index[df["local_date"] == row["local_date"]].tolist()
        last_i = same_day[-1]
        exit_i = last_i
        exit_price = float(df.iloc[last_i]["close"])
        exit_reason = "session_close"

    # Apply adverse slippage on exit (never favorable). target_gap uses the
    # target as the base price; everything else uses the observed exit price.
    base = plan.target if exit_reason == "target_gap" else exit_price
    exit_price = base * (1 - exit_slip * direction)

    gross = direction * (exit_price - entry) * plan.quantity
    fees = (entry + exit_price) * plan.quantity * float(r["taker_fee_rate"])
    net = gross - fees

    return {
        "exit_i": exit_i,
        "exit_price": exit_price,
        "exit_reason": exit_reason,
        "gross": gross,
        "fees": fees,
        "net": net,
    }


def compute_metrics(trades_df: pd.DataFrame, initial_equity: float) -> dict:
    if trades_df.empty:
        return {
            "initial_equity": initial_equity, "final_equity": initial_equity,
            "total_trades": 0, "win_rate_pct": 0.0,
            "profit_factor": None, "net_pnl": 0.0, "max_drawdown_pct": 0.0,
        }

    wins = trades_df[trades_df["net_pnl_usdc"] > 0]
    losses = trades_df[trades_df["net_pnl_usdc"] < 0]
    gross_profit = float(wins["net_pnl_usdc"].sum())
    gross_loss = abs(float(losses["net_pnl_usdc"].sum()))
    equity_curve = pd.Series([initial_equity] + trades_df["equity_after"].tolist())
    peaks = equity_curve.cummax()
    drawdown = (equity_curve - peaks) / peaks
    final_equity = float(trades_df["equity_after"].iloc[-1])

    return {
        "initial_equity": initial_equity,
        "final_equity": final_equity,
        "net_pnl": final_equity - initial_equity,
        "return_pct": (final_equity / initial_equity - 1) * 100,
        "total_trades": int(len(trades_df)),
        "wins": int(len(wins)),
        "losses": int(len(losses)),
        "win_rate_pct": float(len(wins) / len(trades_df) * 100),
        "profit_factor": gross_profit / gross_loss if gross_loss > 0 else None,
        "max_drawdown_pct": abs(float(drawdown.min())) * 100,
        "average_net_pnl": float(trades_df["net_pnl_usdc"].mean()),
        "long_trades": int((trades_df["side"] == "long").sum()),
        "short_trades": int((trades_df["side"] == "short").sum()),
    }


def run_backtest(candles: pd.DataFrame, cfg: dict) -> tuple[pd.DataFrame, dict]:
    # Handle both old and new strategy config formats
    s_raw = cfg["strategy"]
    if isinstance(s_raw, dict) and s_raw.get("name") and "params" in s_raw:
        # New format: {"name": "orb", "params": {...}}
        s = s_raw["params"]
    else:
        # Old format: {"timezone": ..., "reward_risk": ..., ...}
        s = s_raw
    r, b = cfg["risk"], cfg["backtest"]
    df = find_signals(candles, s)

    equity = float(b["initial_equity"])
    initial_equity = equity
    trades = []
    i = 0
    while i < len(df) - 1:
        row = df.iloc[i]
        side = "long" if row["long_signal"] else "short" if row["short_signal"] else None
        if side is None:
            i += 1
            continue

        risk_cfg = RiskConfig(
            risk_fraction=_env_float("ORB_RISK_RISK_PER_TRADE", float(r["risk_per_trade"])),
            leverage=_env_float("ORB_RISK_LEVERAGE", float(r["leverage"])),
            max_leverage=_env_float("ORB_RISK_MAX_LEVERAGE", float(r["max_leverage"])),
            reward_risk=_env_float("ORB_RISK_REWARD_RISK", float(s["reward_risk"])),
            fee_rate=_env_float("ORB_RISK_TAKER_FEE_RATE", float(r["taker_fee_rate"])),
            slippage_bps=_env_float("ORB_RISK_SLIPPAGE_BPS", float(r["slippage_bps"])),
            quantity_step=_env_float("ORB_RISK_QUANTITY_STEP", float(r["quantity_step"])),
            min_quantity=_env_float("ORB_RISK_MIN_QUANTITY", float(r["min_quantity"])),
            max_margin_fraction=_env_float("ORB_RISK_MAX_MARGIN_FRACTION", float(r["max_margin_fraction"])),
        )

        entered = enter_trade(df, i, row, side, risk_cfg, equity, r)
        if entered is None:
            i += 1
            continue
        plan, entry, entry_i, entry_bar = entered

        exit_info = exit_trade(df, entry_i, side, row, plan, entry_bar, entry, r)
        equity += exit_info["net"]

        trades.append({
            "session": str(row["local_date"]),
            "side": side,
            "signal_time_utc": str(row["timestamp"]),
            "entry_time_utc": str(entry_bar["timestamp"]),
            "exit_time_utc": str(df.iloc[exit_info["exit_i"]]["timestamp"]),
            "entry": entry,
            "stop": plan.stop,
            "target": plan.target,
            "exit": exit_info["exit_price"],
            "quantity_btc": plan.quantity,
            "notional_usdc": plan.notional,
            "margin_estimate_usdc": plan.margin_required,
            "risk_budget_usdc": plan.risk_budget,
            "estimated_initial_risk_usdc": plan.estimated_loss,
            "gross_pnl_usdc": exit_info["gross"],
            "fees_usdc": exit_info["fees"],
            "net_pnl_usdc": exit_info["net"],
            "equity_after": equity,
            "exit_reason": exit_info["exit_reason"],
        })
        # One trade per NY session; skip to the exit bar.
        i = max(exit_info["exit_i"] + 1, i + 1)

    trades_df = pd.DataFrame(trades)
    metrics = compute_metrics(trades_df, initial_equity)
    return trades_df, metrics


def save_backtest(trades: pd.DataFrame, metrics: dict, output_dir: str) -> None:
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    trades.to_csv(out / "trades.csv", index=False)
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
