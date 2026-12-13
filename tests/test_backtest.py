import pandas as pd
from orb_bot.bot.backtest import run_backtest


def make_trade_day():
    # 09:15-09:40 NY = 14:15-14:40 UTC on 2025-01-06 (EST).
    times = pd.date_range("2025-01-06 14:15:00+00:00", periods=6, freq="5min")
    return pd.DataFrame({
        "timestamp": times,
        "open":   [100, 100.2, 100.1, 100.2, 101.5, 102.0],
        "high":   [100.5, 100.6, 100.7, 101.5, 102.0, 102.5],
        "low":    [99.8, 99.9, 99.7, 100.1, 101.0, 101.5],
        "close":  [100.2, 100.1, 100.3, 101.2, 101.8, 102.0],
        "volume": [1, 1, 1, 1, 1, 1],
    })


def cfg():
    return {
        "exchange": {"id": "hyperliquid", "symbol": "BTC/USDC:USDC", "timeframe": "5m"},
        "strategy": {
            "timezone": "America/New_York",
            "range_start": "09:15",
            "range_candles": 3,
            "session_start": "09:30",
            "require_bullish_bearish_body": True,
            "max_trades_per_session": 1,
            "stop_mode": "opposite_range_edge",
            "reward_risk": 1.0,
        },
        "risk": {
            "risk_per_trade": 0.01,
            "leverage": 10.0,
            "max_leverage": 10.0,
            "taker_fee_rate": 0.0005,
            "slippage_bps": 2.0,
            "quantity_step": 0.001,
            "min_quantity": 0.001,
            "max_margin_fraction": 0.95,
        },
        "backtest": {"initial_equity": 10000.0},
    }


def test_one_long_trade_closes_at_session_end():
    df = make_trade_day()
    # Candle at index 3 (09:30 open): close 101.2 > ORH (100.7) => long signal.
    # Entry at open of candle 4 (101.5). Stop 99.7, target 103.3.
    # Candle 4 high 102.0 < target, low 101.0 > stop. Candle 5 closes session.
    trades, metrics = run_backtest(df, cfg())
    assert len(trades) == 1
    assert trades.iloc[0]["side"] == "long"
    assert trades.iloc[0]["exit_reason"] == "session_close"
    assert metrics["total_trades"] == 1
