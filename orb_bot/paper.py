from __future__ import annotations
import json
from pathlib import Path
import pandas as pd

from .strategy import build_orb_signals
from .risk import build_position_plan


def evaluate_latest_closed_candle(candles: pd.DataFrame, cfg: dict):
    """
    Evaluates the last fully closed candle in a supplied OHLCV frame.
    This module only creates a paper-trade plan; it does not send orders.
    """
    s, r = cfg["strategy"], cfg["risk"]
    signals = build_orb_signals(
        candles,
        timezone=s["timezone"],
        range_start=s["range_start"],
        range_candles=s["range_candles"],
        session_start=s["session_start"],
        require_body=s["require_bullish_bearish_body"],
    )
    if signals.empty:
        return None
    row = signals.iloc[-1]
    if not (row["long_signal"] or row["short_signal"]):
        return None
    side = "long" if row["long_signal"] else "short"
    return build_position_plan(
        side=side,
        entry=float(row["close"]),  # paper signal reference only; actual next-bar fill must be modeled separately
        orb_high=float(row["orb_high"]),
        orb_low=float(row["orb_low"]),
        equity=float(cfg["backtest"]["initial_equity"]),
        risk_fraction=float(r["risk_per_trade"]),
        leverage=float(r["leverage"]),
        max_leverage=float(r["max_leverage"]),
        reward_risk=float(s["reward_risk"]),
        fee_rate=float(r["taker_fee_rate"]),
        slippage_bps=float(r["slippage_bps"]),
        quantity_step=float(r["quantity_step"]),
        min_quantity=float(r["min_quantity"]),
        max_margin_fraction=float(r["max_margin_fraction"]),
    )


def save_paper_state(path: str, state: dict):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(state, indent=2), encoding="utf-8")
