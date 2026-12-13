from __future__ import annotations
import pandas as pd


def build_orb_signals(
    candles: pd.DataFrame,
    timezone: str = "America/New_York",
    range_start: str = "09:15",
    range_candles: int = 3,
    session_start: str = "09:30",
    require_body: bool = True,
) -> pd.DataFrame:
    """
    Signal is evaluated only after a candle is closed.
    Input timestamps are candle OPEN times in UTC.
    Entry is not performed here; backtest fills at the NEXT candle open.
    """
    if range_candles != 3:
        raise ValueError("Baseline ORB expects 3 range candles.")

    df = candles.copy().reset_index(drop=True)
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    local = df["timestamp"].dt.tz_convert(timezone)
    df["local_date"] = local.dt.date
    df["local_hhmm"] = local.dt.strftime("%H:%M")

    start_h, start_m = map(int, range_start.split(":"))
    range_times = [
        (pd.Timestamp("2000-01-01") + pd.Timedelta(minutes=5*i)
         + pd.Timedelta(hours=start_h, minutes=start_m)).strftime("%H:%M")
        for i in range(range_candles)
    ]

    df["orb_high"] = float("nan")
    df["orb_low"] = float("nan")
    df["orb_ready"] = False
    df["long_signal"] = False
    df["short_signal"] = False
    df["signal_side"] = ""

    session_start_minutes = int(session_start[:2]) * 60 + int(session_start[3:])
    local_minutes = local.dt.hour * 60 + local.dt.minute

    for day, idx in df.groupby("local_date", sort=False).groups.items():
        day_idx = list(idx)
        day_rows = df.loc[day_idx]
        range_rows = day_rows[day_rows["local_hhmm"].isin(range_times)]
        # Require all three exact opening timestamps, no duplicates.
        if len(range_rows) != range_candles or set(range_rows["local_hhmm"]) != set(range_times):
            continue

        # Ensure exact 5-minute spacing and that each range candle exists.
        ordered = range_rows.sort_values("timestamp")
        ts = ordered["timestamp"].tolist()
        if any((ts[i+1] - ts[i]).total_seconds() != 300 for i in range(len(ts)-1)):
            continue

        orb_high = float(ordered["high"].max())
        orb_low = float(ordered["low"].min())
        if orb_high <= orb_low:
            continue

        # Publish the range only from the 09:30 candle onward.
        after_open_idx = [
            i for i in day_idx
            if local_minutes.iloc[i] >= session_start_minutes
        ]
        for i in after_open_idx:
            df.at[i, "orb_high"] = orb_high
            df.at[i, "orb_low"] = orb_low
            df.at[i, "orb_ready"] = True

        # First valid breakout per session only.
        previous_close = None
        taken = False
        for i in day_idx:
            if i not in after_open_idx:
                previous_close = float(df.at[i, "close"])
                continue
            if taken:
                previous_close = float(df.at[i, "close"])
                continue

            close = float(df.at[i, "close"])
            open_ = float(df.at[i, "open"])
            body_ok_long = (close > open_) if require_body else True
            body_ok_short = (close < open_) if require_body else True

            long_cross = close > orb_high and previous_close is not None and previous_close <= orb_high
            short_cross = close < orb_low and previous_close is not None and previous_close >= orb_low

            if long_cross and body_ok_long:
                df.at[i, "long_signal"] = True
                df.at[i, "signal_side"] = "long"
                taken = True
            elif short_cross and body_ok_short:
                df.at[i, "short_signal"] = True
                df.at[i, "signal_side"] = "short"
                taken = True

            previous_close = close

    return df
