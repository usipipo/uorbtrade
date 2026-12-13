import pandas as pd
from orb_bot.strategy import build_orb_signals


def make_day():
    # UTC timestamps corresponding to 09:15-09:40 New York on 2025-01-06 (EST).
    times = pd.date_range("2025-01-06 14:15:00+00:00", periods=6, freq="5min")
    return pd.DataFrame({
        "timestamp": times,
        "open":   [100, 100.2, 100.1, 100.2, 101.2, 101.5],
        "high":   [100.5, 100.6, 100.7, 101.5, 101.8, 102.0],
        "low":    [99.8, 99.9, 99.7, 100.1, 101.0, 101.2],
        "close":  [100.2, 100.1, 100.3, 101.2, 101.5, 101.8],
        "volume": [1, 1, 1, 1, 1, 1],
    })


def test_first_breakout_only():
    result = build_orb_signals(make_day())
    assert bool(result.iloc[3]["long_signal"]) is True
    assert bool(result.iloc[4]["long_signal"]) is False
    assert int(result["long_signal"].sum()) == 1


def test_no_signal_when_only_wick_breaks():
    df = make_day()
    df.loc[3, "high"] = 101.5
    df.loc[3, "close"] = 100.4  # inside range: wick-only breach
    df.loc[4, "open"] = 100.4
    df.loc[4, "close"] = 100.5
    df.loc[5, "open"] = 100.5
    df.loc[5, "close"] = 100.6
    result = build_orb_signals(df)
    assert int(result["long_signal"].sum()) == 0
    assert int(result["short_signal"].sum()) == 0
