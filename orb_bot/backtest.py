from __future__ import annotations
from dataclasses import asdict
from pathlib import Path
import json
import os

import pandas as pd

from .strategy import build_orb_signals
from .risk import RiskConfig, build_position_plan


def _env_float(name: str, default: float) -> float:
    v = os.environ.get(name)
    return float(v) if v is not None else default


def run_backtest(candles: pd.DataFrame, cfg: dict) -> tuple[pd.DataFrame, dict]:
    s, r, b = cfg["strategy"], cfg["risk"], cfg["backtest"]
    df = build_orb_signals(
        candles,
        timezone=s["timezone"],
        range_start=s["range_start"],
        range_candles=s["range_candles"],
        session_start=s["session_start"],
        require_body=s["require_bullish_bearish_body"],
    )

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

        # Signal is only known at the close of candle i.
        # Simulated market entry occurs at the OPEN of candle i+1.
        entry_i = i + 1
        entry_bar = df.iloc[entry_i]
        raw_entry = float(entry_bar["open"])
        slip = float(r["slippage_bps"]) / 10000.0
        entry = raw_entry * (1 + slip if side == "long" else 1 - slip)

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
        plan = build_position_plan(
            side=side,
            entry=entry,
            orb_high=float(row["orb_high"]),
            orb_low=float(row["orb_low"]),
            equity=equity,
            config=risk_cfg,
        )
        if plan is None:
            i += 1
            continue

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
            if side == "long":
                if o <= plan.stop:
                    exit_i, exit_price, exit_reason = j, o, "stop_gap"
                    break
                if o >= plan.target:
                    exit_i, exit_price, exit_reason = j, o, "target_gap"
                    break
                hit_sl, hit_tp = l <= plan.stop, h >= plan.target
            else:
                if o >= plan.stop:
                    exit_i, exit_price, exit_reason = j, o, "stop_gap"
                    break
                if o <= plan.target:
                    exit_i, exit_price, exit_reason = j, o, "target_gap"
                    break
                hit_sl, hit_tp = h >= plan.stop, l <= plan.target

            if hit_sl:  # conservative if both SL and TP touched in same bar
                exit_i, exit_price, exit_reason = j, plan.stop, "stop"
                break
            if hit_tp:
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

        exit_slip = float(r["slippage_bps"]) / 10000.0
        if exit_reason == "target_gap":
            # Conservative: do not grant favorable gap improvement.
            exit_price = plan.target * (1 - exit_slip if side == "long" else 1 + exit_slip)
        else:
            # Adverse exit slippage (stop, stop_gap, session_close).
            exit_price = exit_price * (1 - exit_slip if side == "long" else 1 + exit_slip)

        direction = 1 if side == "long" else -1
        gross = direction * (exit_price - entry) * plan.quantity
        fees = (entry + exit_price) * plan.quantity * float(r["taker_fee_rate"])
        net = gross - fees
        equity += net

        trades.append({
            "session": str(row["local_date"]),
            "side": side,
            "signal_time_utc": str(row["timestamp"]),
            "entry_time_utc": str(entry_bar["timestamp"]),
            "exit_time_utc": str(df.iloc[exit_i]["timestamp"]),
            "entry": entry,
            "stop": plan.stop,
            "target": plan.target,
            "exit": exit_price,
            "quantity_btc": plan.quantity,
            "notional_usdc": plan.notional,
            "margin_estimate_usdc": plan.margin_required,
            "risk_budget_usdc": plan.risk_budget,
            "estimated_initial_risk_usdc": plan.estimated_loss,
            "gross_pnl_usdc": gross,
            "fees_usdc": fees,
            "net_pnl_usdc": net,
            "equity_after": equity,
            "exit_reason": exit_reason,
        })
        # One trade per NY session; skip to the exit bar.
        i = max(exit_i + 1, i + 1)

    trades_df = pd.DataFrame(trades)
    if trades_df.empty:
        metrics = {
            "initial_equity": initial_equity, "final_equity": equity,
            "total_trades": 0, "win_rate_pct": 0.0,
            "profit_factor": None, "net_pnl": 0.0, "max_drawdown_pct": 0.0,
        }
        return trades_df, metrics

    wins = trades_df[trades_df["net_pnl_usdc"] > 0]
    losses = trades_df[trades_df["net_pnl_usdc"] < 0]
    gross_profit = float(wins["net_pnl_usdc"].sum())
    gross_loss = abs(float(losses["net_pnl_usdc"].sum()))
    equity_curve = pd.Series([initial_equity] + trades_df["equity_after"].tolist())
    peaks = equity_curve.cummax()
    drawdown = (equity_curve - peaks) / peaks

    metrics = {
        "initial_equity": initial_equity,
        "final_equity": equity,
        "net_pnl": equity - initial_equity,
        "return_pct": (equity / initial_equity - 1) * 100,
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
    return trades_df, metrics


def save_backtest(trades: pd.DataFrame, metrics: dict, output_dir: str) -> None:
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    trades.to_csv(out / "trades.csv", index=False)
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
