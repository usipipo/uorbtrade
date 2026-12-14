"""
Data commands for uorbtrade CLI - download, list historical data.
"""

import logging
from pathlib import Path
from typing import Any

from orb_bot.data import fetch_historical_ohlcv, save_csv, load_csv, validate_exchange_connection
from orb_bot.config import load_config
from orb_bot.pairlist import load_pairlist, dynamic_expand_pairlist

logger = logging.getLogger(__name__)


def start_download_data(args: dict[str, Any]) -> None:
    """Download historical OHLCV data from exchange."""
    config_path = args.get("config", "user_data/config/config.yaml")
    if isinstance(config_path, list):
        config_path = config_path[0]

    cfg = load_config(config_path)
    config_dict = cfg.raw

    # Validate exchange connection and get exchange instance
    try:
        exchange = validate_exchange_connection(config_dict)
    except Exception as e:
        logger.error(f"Failed to connect to exchange: {e}")
        return

    # Get pairs - use CLI arg, or load from pairlist config
    pairs = args.get("pairs")
    if pairs is None:
        # Load pairlist from config (static or dynamic)
        pairlist = load_pairlist(config_dict, exchange)
        pairs = pairlist.gen_pairlist()
        if not pairs:
            logger.warning("No pairs found in pairlist. Check config.")
            return
        logger.info(f"Using pairs from pairlist ({pairlist.name}): {pairs}")
    elif isinstance(pairs, str):
        pairs = [pairs]

    # Get timeframes
    timeframes = args.get("timeframes", [config_dict.get("exchange", {}).get("timeframe", "5m")])

    # Get timerange
    timerange = args.get("timerange")
    if timerange:
        # Parse timerange format: 20250101-20251231
        if "-" in timerange:
            since, until = timerange.split("-", 1)
            since_iso = f"{since[:4]}-{since[4:6]}-{since[6:8]}T00:00:00Z"
            until_iso = f"{until[:4]}-{until[4:6]}-{until[6:8]}T23:59:59Z"
        else:
            logger.error("Timerange must be in format YYYYMMDD-YYYYMMDD")
            return
    else:
        since_iso = "2025-01-01T00:00:00Z"
        until_iso = None

    # Get datadir
    datadir = Path(args.get("datadir", "user_data/data"))

    # Get data format
    dataformat = args.get("dataformat_ohlcv", "csv")

    erase = args.get("erase", False)

    for pair in pairs:
        for timeframe in timeframes:
            logger.info(f"Downloading {pair} {timeframe} from {exchange.name}...")
            try:
                df = fetch_historical_ohlcv(
                    exchange=exchange,
                    symbol=pair,
                    timeframe=timeframe,
                    since_iso=since_iso,
                    until_iso=until_iso,
                )

                if df.empty:
                    logger.warning(f"No data returned for {pair} {timeframe}")
                    continue

                # Determine output path
                safe_pair = pair.replace("/", "_").replace(":", "_")
                output_file = datadir / f"{safe_pair}_{timeframe}.{dataformat}"

                if dataformat == "csv":
                    save_csv(df, str(output_file))
                elif dataformat == "json":
                    df.to_json(output_file, orient="records", date_format="iso")
                elif dataformat == "feather":
                    df.to_feather(output_file)
                elif dataformat == "parquet":
                    df.to_parquet(output_file)
                else:
                    logger.error(f"Unsupported data format: {dataformat}")
                    return

                logger.info(f"Saved {len(df)} candles to {output_file}")

            except Exception as e:
                logger.error(f"Failed to download {pair} {timeframe}: {e}")


def start_list_data(args: dict[str, Any]) -> None:
    """List available historical data files."""
    datadir = Path(args.get("datadir", "user_data/data"))
    exchange = args.get("exchange", "hyperliquid")
    dataformat = args.get("dataformat_ohlcv", "csv")
    pairs = args.get("pairs")
    show_timerange = args.get("show_timerange", False)

    if not datadir.exists():
        logger.warning(f"Data directory `{datadir}` does not exist.")
        return

    files = list(datadir.glob(f"*.{dataformat}"))
    if not files:
        logger.info(f"No {dataformat} files found in `{datadir}`")
        return

    print(f"Found {len(files)} data file(s) in `{datadir}`:")
    for f in sorted(files):
        print(f"  {f.name}")
        if show_timerange:
            try:
                df = load_csv(str(f))
                if not df.empty:
                    print(f"    Range: {df['timestamp'].min()} to {df['timestamp'].max()}")
                    print(f"    Rows: {len(df)}")
            except Exception as e:
                print(f"    Error reading: {e}")