from __future__ import annotations
from pathlib import Path
import logging
import time
import ccxt
import pandas as pd

logger = logging.getLogger(__name__)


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


def _create_exchange(config: dict) -> ccxt.Exchange:
    """Create and configure exchange instance from config."""
    exchange_name = config.get("exchange", {}).get("name", "hyperliquid")
    ex_class = getattr(ccxt, exchange_name)

    # Build exchange options
    options = {"defaultType": config.get("exchange", {}).get("default_type", "swap")}

    exchange = ex_class({
        "enableRateLimit": True,
        "options": options,
        "apiKey": config.get("exchange", {}).get("key", ""),
        "secret": config.get("exchange", {}).get("secret", ""),
        "password": config.get("exchange", {}).get("password", ""),
    })

    if config.get("exchange", {}).get("testnet", False):
        if not getattr(exchange, "urls", {}).get("test"):
            raise RuntimeError(f"CCXT adapter for {exchange_name} does not advertise a test URL.")
        exchange.set_sandbox_mode(True)

    return exchange


def fetch_historical_ohlcv(
    exchange: ccxt.Exchange,
    symbol: str,
    timeframe: str,
    since_iso: str,
    until_iso: str | None = None,
    limit: int = 500,
) -> pd.DataFrame:
    since = exchange.parse8601(since_iso)
    until = exchange.parse8601(until_iso) if until_iso else None
    rows = []
    cursor = since
    max_iterations = 100  # Safety limit
    iteration = 0

    while iteration < max_iterations:
        batch = exchange.fetch_ohlcv(symbol, timeframe=timeframe, since=cursor, limit=limit)
        if not batch:
            break
        rows.extend(batch)
        last_ts = batch[-1][0]
        next_cursor = last_ts + 1

        # If cursor doesn't advance, we're stuck (exchange ignores since)
        if next_cursor <= cursor:
            # Exchange returned data but cursor didn't advance - likely ignoring since parameter
            # Fetch one more batch to see if we get different data
            if len(batch) < limit:
                break  # Got all available data
            # Continue with same cursor to avoid infinite loop
            # but limit iterations to prevent hanging
        else:
            cursor = next_cursor

        # If we have an until bound and the last timestamp is past it,
        # we can stop (but only if cursor actually advanced)
        if until is not None and last_ts >= until and next_cursor > cursor:
            break

        if len(batch) < 2:
            break

        time.sleep(exchange.rateLimit / 1000)
        iteration += 1

    if not rows:
        raise RuntimeError("Exchange returned no OHLCV data.")

    df = pd.DataFrame(rows, columns=OHLCV_COLUMNS)
    df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)

    # Filter by until if specified
    if until is not None:
        df = df[df["timestamp"] <= pd.Timestamp(until_iso)]

    # Filter by since if specified (in case exchange returned earlier data)
    df = df[df["timestamp"] >= pd.Timestamp(since_iso)]

    return normalize_ohlcv(df)


def save_csv(df: pd.DataFrame, path: str) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    normalize_ohlcv(df).to_csv(p, index=False)


def validate_exchange_connection(config: dict) -> ccxt.Exchange:
    """Validate that the exchange is reachable and return the exchange instance.

    Args:
        config: Configuration dictionary with exchange settings

    Returns:
        Initialized and validated exchange instance

    Raises:
        RuntimeError: If exchange is unreachable or invalid
    """
    exchange = _create_exchange(config)
    try:
        exchange.load_markets()
        logger.info(f"Exchange {exchange.name} connection validated successfully")
        return exchange
    except Exception as e:
        logger.error(f"Exchange {exchange.name} connection failed: {e}")
        raise RuntimeError(f"Failed to connect to exchange {exchange.name}: {e}")
