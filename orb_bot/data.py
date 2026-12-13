from __future__ import annotations
from pathlib import Path
import time
import ccxt
import pandas as pd


OHLCV_COLUMNS = ["timestamp", "open", "high", "low", "close", "volume"]


def normalize_ohlcv(df: pd.DataFrame) -> pd.DataFrame:
    missing = set(OHLCV_COLUMNS) - set(df.columns)
    if missing:
        raise ValueError(f"Missing OHLCV columns: {sorted(missing)}")
    out = df[OHLCV_COLUMNS].copy()
    out["timestamp"] = pd.to_datetime(out["timestamp"], utc=True, errors="coerce")
    for col in ["open", "high", "low", "close", "volume"]:
        out[col] = pd.to_numeric(out[col], errors="coerce")
    out = out.dropna().sort_values("timestamp")
    out = out.drop_duplicates("timestamp", keep="last").reset_index(drop=True)
    if (out[["high", "low", "open", "close"]] <= 0).any().any():
        raise ValueError("OHLC prices must be positive.")
    if (out["high"] < out["low"]).any():
        raise ValueError("Invalid OHLC candle: high < low.")
    return out


def load_csv(path: str) -> pd.DataFrame:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"CSV not found: {p}")
    return normalize_ohlcv(pd.read_csv(p))


def fetch_historical_ohlcv(
    exchange_id: str,
    symbol: str,
    timeframe: str,
    since_iso: str,
    until_iso: str | None = None,
    limit: int = 500,
    testnet: bool = False,
) -> pd.DataFrame:
    if exchange_id != "hyperliquid":
        raise ValueError("This downloader is currently configured for Hyperliquid only.")
    ex_class = getattr(ccxt, exchange_id)
    exchange = ex_class({"enableRateLimit": True, "options": {"defaultType": "swap"}})
    if testnet:
        # Do not assume sandbox support: fail explicitly unless the installed
        # CCXT adapter advertises it.
        if not getattr(exchange, "urls", {}).get("test"):
            raise RuntimeError("CCXT adapter does not advertise a test URL; refusing to guess a testnet endpoint.")
        exchange.set_sandbox_mode(True)

    since = exchange.parse8601(since_iso)
    until = exchange.parse8601(until_iso) if until_iso else None
    rows = []
    cursor = since
    while True:
        batch = exchange.fetch_ohlcv(symbol, timeframe=timeframe, since=cursor, limit=limit)
        if not batch:
            break
        rows.extend(batch)
        last_ts = batch[-1][0]
        next_cursor = last_ts + 1
        if next_cursor <= cursor:
            break
        cursor = next_cursor
        if until is not None and last_ts >= until:
            break
        if len(batch) < 2:
            break
        time.sleep(exchange.rateLimit / 1000)

    if not rows:
        raise RuntimeError("Exchange returned no OHLCV data.")
    df = pd.DataFrame(rows, columns=OHLCV_COLUMNS)
    df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
    if until is not None:
        df = df[df["timestamp"] <= pd.Timestamp(until_iso)]
    return normalize_ohlcv(df)


def save_csv(df: pd.DataFrame, path: str) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    normalize_ohlcv(df).to_csv(p, index=False)
