"""End-to-end tests for the ORB strategy flow.

Covers the full pipeline end to end with synthetic OHLCV data:

    OHLCV candles -> build_orb_signals (signals) -> run_backtest
        (entries / exits / PnL) -> save_trade (SQLite) ->
        save_trade_reports (daily / weekly / monthly).

All data is synthetic and deterministic; no network or real exchange is used.
"""

from __future__ import annotations

import pandas as pd

from orb_bot.bot.backtest import run_backtest
from orb_bot.report import save_trade_reports
from orb_bot.store import save_trade, get_performance_summary


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _ny_timestamp(hour: int, minute: int, day: str = "2025-01-06") -> pd.Timestamp:
    """A UTC timestamp that is `hour:minute` in New York (EST = UTC-5, January)."""
    return pd.Timestamp(f"{day} {hour:02d}:{minute:02d}:00+00:00") - pd.Timedelta(hours=5)


def make_trading_day(
    day: str,
    *,
    orb_high: float,
    orb_low: float,
    breakout_side: str | None = None,
    breakout_px: float | None = None,
    exit_px: float | None = None,
    exit_reason: str | None = None,
    bars_after_open: int = 8,
) -> pd.DataFrame:
    """Build one NY trading day of 5m candles.

    The first three 5m bars (09:15, 09:20, 09:25 NY) form the opening range.
    From 09:30 NY onward, price can break out long/short. If ``breakout_side``
    is set, the breakout bar closes beyond the range edge and a subsequent bar
    can hit the exit price (target/stop) or the session flattens at close.
    """
    rows: list[dict] = []
    base = pd.Timestamp(f"{day} 09:15:00-05:00").tz_convert("UTC")

    def bar(ts: pd.Timestamp, o: float, h: float, l: float, c: float) -> dict:
        return {
            "timestamp": ts,
            "open": o,
            "high": h,
            "low": l,
            "close": c,
            "volume": 1.0,
        }

    # --- Opening range: 09:15, 09:20, 09:25 NY --------------------------------
    range_bars = [
        (orb_low, orb_high, orb_low, (orb_low + orb_high) / 2),   # 09:15
        (orb_low, orb_high, orb_low, (orb_low + orb_high) / 2),   # 09:20
        (orb_low, orb_high, orb_low, (orb_low + orb_high) / 2),   # 09:25
    ]
    for i, (o, h, l, c) in enumerate(range_bars):
        rows.append(bar(base + pd.Timedelta(minutes=5 * i), o, h, l, c))

    # --- Post-open bars: 09:30 onward ---------------------------------------
    ts = base + pd.Timedelta(minutes=15)  # 09:30 NY
    prev_close = (orb_low + orb_high) / 2

    if breakout_side == "long" and breakout_px is not None:
        # Breakout bar: close above ORH with bullish body.
        rows.append(bar(ts, prev_close, breakout_px, prev_close, breakout_px))
        prev_close = breakout_px
        ts += pd.Timedelta(minutes=5)

        # Follow-up bar that hits exit (target/stop) or just drifts.
        if exit_px is not None and exit_reason in ("target", "stop"):
            rows.append(bar(ts, breakout_px, max(breakout_px, exit_px),
                            min(breakout_px, exit_px), exit_px))
            prev_close = exit_px
            ts += pd.Timedelta(minutes=5)
    elif breakout_side == "short" and breakout_px is not None:
        rows.append(bar(ts, prev_close, prev_close, breakout_px, breakout_px))
        prev_close = breakout_px
        ts += pd.Timedelta(minutes=5)

        if exit_px is not None and exit_reason in ("target", "stop"):
            rows.append(bar(ts, breakout_px, max(breakout_px, exit_px),
                            min(breakout_px, exit_px), exit_px))
            prev_close = exit_px
            ts += pd.Timedelta(minutes=5)

    # --- Fill the rest of the session with flat candles ----------------------
    while ts <= base + pd.Timedelta(hours=6, minutes=45):  # until ~16:00 NY
        rows.append(bar(ts, prev_close, prev_close + 0.05, prev_close - 0.05, prev_close))
        ts += pd.Timedelta(minutes=5)

    return pd.DataFrame(rows)


def make_multi_day_dataframe(days: list[pd.DataFrame]) -> pd.DataFrame:
    """Concatenate daily DataFrames into one normalized OHLCV frame."""
    df = pd.concat(days, ignore_index=True)
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    for col in ["open", "high", "low", "close", "volume"]:
        df[col] = pd.to_numeric(df[col])
    return df.sort_values("timestamp").reset_index(drop=True)


def cfg(extra_risk: dict | None = None) -> dict:
    risk = {
        "risk_per_trade": 0.01,
        "leverage": 10.0,
        "max_leverage": 10.0,
        "taker_fee_rate": 0.0005,
        "slippage_bps": 2.0,
        "quantity_step": 0.001,
        "min_quantity": 0.001,
        "max_margin_fraction": 0.95,
    }
    if extra_risk:
        risk.update(extra_risk)
    return {
        "exchange": {"symbol": "BTC/USDC:USDC", "timeframe": "5m"},
        "strategy": {
            "name": "orb",
            "params": {
                "timezone": "America/New_York",
                "range_start": "09:15",
                "range_candles": 3,
                "session_start": "09:30",
                "require_bullish_bearish_body": True,
                "reward_risk": 1.0,
                "stop_mode": "opposite_range_edge",
            },
        },
        "risk": risk,
        "backtest": {"initial_equity": 10000.0},
    }


# ---------------------------------------------------------------------------
# E2E: long breakout -> target hit
# ---------------------------------------------------------------------------

def test_e2e_long_breakout_hits_target():
    """LONG breakout above ORH, price rallies to target: net PnL > 0."""
    day = make_trading_day(
        "2025-01-06",
        orb_high=101.0, orb_low=99.0,
        breakout_side="long", breakout_px=101.5,
        exit_px=104.0, exit_reason="target",
    )
    df = make_multi_day_dataframe([day])
    trades, metrics = run_backtest(df, cfg())

    assert len(trades) == 1
    t = trades.iloc[0]
    assert t["side"] == "long"
    assert t["entry"] > 101.0          # entered above ORH
    assert t["stop"] == 99.0           # stop at ORL
    assert t["target"] > t["entry"]    # target above entry (1:1)
    assert t["exit_reason"] == "target"
    assert t["net_pnl_usdc"] > 0       # profitable
    assert metrics["total_trades"] == 1
    assert metrics["win_rate_pct"] == 100.0


# ---------------------------------------------------------------------------
# E2E: short breakout -> stop hit
# ---------------------------------------------------------------------------

def test_e2e_short_breakout_hits_stop():
    """SHORT breakout below ORL, price rallies to stop: net PnL < 0."""
    day = make_trading_day(
        "2025-01-07",
        orb_high=101.0, orb_low=99.0,
        breakout_side="short", breakout_px=98.5,
        exit_px=101.0, exit_reason="stop",
    )
    df = make_multi_day_dataframe([day])
    trades, metrics = run_backtest(df, cfg())

    assert len(trades) == 1
    t = trades.iloc[0]
    assert t["side"] == "short"
    assert t["entry"] < 99.0           # entered below ORL
    assert t["stop"] == 101.0          # stop at ORH
    assert t["target"] < t["entry"]    # target below entry (1:1)
    assert t["exit_reason"] == "stop"
    assert t["net_pnl_usdc"] < 0       # losing trade
    assert metrics["win_rate_pct"] == 0.0


# ---------------------------------------------------------------------------
# E2E: no breakout -> no trades
# ---------------------------------------------------------------------------

def test_e2e_no_breakout_no_trades():
    """Price stays inside the opening range all day: zero signals, zero trades."""
    day = make_trading_day(
        "2025-01-08",
        orb_high=101.0, orb_low=99.0,
        breakout_side=None,
    )
    df = make_multi_day_dataframe([day])
    trades, metrics = run_backtest(df, cfg())

    assert len(trades) == 0
    assert metrics["total_trades"] == 0
    assert metrics["net_pnl"] == 0.0


# ---------------------------------------------------------------------------
# E2E: multi-day -> one trade per session max
# ---------------------------------------------------------------------------

def test_e2e_multi_day_one_trade_per_session():
    """Three days: two with breakouts, one without -> exactly two trades."""
    d_long = make_trading_day(
        "2025-01-06", orb_high=101.0, orb_low=99.0,
        breakout_side="long", breakout_px=101.5, exit_px=104.0, exit_reason="target",
    )
    d_none = make_trading_day(
        "2025-01-07", orb_high=101.0, orb_low=99.0, breakout_side=None,
    )
    d_short = make_trading_day(
        "2025-01-08", orb_high=101.0, orb_low=99.0,
        breakout_side="short", breakout_px=98.5, exit_px=95.0, exit_reason="target",
    )
    df = make_multi_day_dataframe([d_long, d_none, d_short])
    trades, metrics = run_backtest(df, cfg())

    assert len(trades) == 2
    assert metrics["total_trades"] == 2
    assert metrics["long_trades"] == 1
    assert metrics["short_trades"] == 1
    # Both sessions traded; middle day produced nothing.
    assert set(trades["session"]) == {"2025-01-06", "2025-01-08"}


# ---------------------------------------------------------------------------
# E2E: persistence + reports round-trip
# ---------------------------------------------------------------------------

def test_e2e_persistence_and_reports(tmp_path):
    """Backtest trades -> save_trade (SQLite) -> save_trade_reports round-trip."""
    day = make_trading_day(
        "2025-01-06", orb_high=101.0, orb_low=99.0,
        breakout_side="long", breakout_px=101.5, exit_px=104.0, exit_reason="target",
    )
    df = make_multi_day_dataframe([day])
    trades, _metrics = run_backtest(df, cfg())

    db_path = str(tmp_path / "uorbtrade.db")

    # Persist each trade. save_trade reads short keys ("entry", "exit").
    for _, t in trades.iterrows():
        save_trade({
            "exit_time_utc": t["exit_time_utc"],
            "side": t["side"],
            "entry": t["entry"],
            "exit": t["exit"],
            "net_pnl_usdc": t["net_pnl_usdc"],
            "gross_pnl_usdc": t["gross_pnl_usdc"],
            "fees_usdc": t["fees_usdc"],
            "quantity_btc": t["quantity_btc"],
            "notional_usdc": t["notional_usdc"],
            "margin_estimate_usdc": t["margin_estimate_usdc"],
            "risk_budget_usdc": t["risk_budget_usdc"],
            "estimated_initial_risk_usdc": t["estimated_initial_risk_usdc"],
            "exit_reason": t["exit_reason"],
            "equity_after": t["equity_after"],
            "timestamp": t["exit_time_utc"],
        }, db_path=db_path)

    # Summary reads back the persisted trade.
    summary = get_performance_summary(db_path=db_path)
    assert "long" in summary

    # Reports: daily / weekly / monthly CSVs.
    save_trade_reports(trades, str(tmp_path))
    daily = tmp_path / "daily_report.csv"
    weekly = tmp_path / "weekly_report.csv"
    monthly = tmp_path / "monthly_report.csv"
    assert daily.exists() and weekly.exists() and monthly.exists()

    daily_df = pd.read_csv(daily)
    assert len(daily_df) == 1
    assert daily_df.iloc[0]["trades"] == 1
    assert daily_df.iloc[0]["net_pnl_usdc"] > 0
    assert daily_df.iloc[0]["win_rate_pct"] == 100.0
