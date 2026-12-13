"""
Strategy commands for uorbtrade CLI - create, list strategies.
"""

import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# Strategy templates
STRATEGY_TEMPLATES = {
    "full": '''from __future__ import annotations
import pandas as pd


def build_signals(
    candles: pd.DataFrame,
    config: dict,
) -> pd.DataFrame:
    """
    Build trading signals from OHLCV candles.

    Args:
        candles: DataFrame with OHLCV columns (timestamp, open, high, low, close, volume)
        config: Strategy configuration dict

    Returns:
        DataFrame with signal columns added (orb_high, orb_low, orb_ready, long_signal, short_signal, signal_side)
    """
    # Extract config parameters
    timezone = config.get("timezone", "America/New_York")
    range_start = config.get("range_start", "09:15")
    range_candles = config.get("range_candles", 3)
    session_start = config.get("session_start", "09:30")
    require_body = config.get("require_bullish_bearish_body", True)

    # TODO: Implement your strategy logic here
    # This is a template - replace with your actual signal generation

    df = candles.copy()
    df["orb_high"] = float("nan")
    df["orb_low"] = float("nan")
    df["orb_ready"] = False
    df["long_signal"] = False
    df["short_signal"] = False
    df["signal_side"] = ""

    return df


# Strategy metadata (optional)
strategy_name = "Custom Strategy"
strategy_version = "1.0.0"
''',
    "minimal": '''from __future__ import annotations
import pandas as pd


def build_signals(
    candles: pd.DataFrame,
    config: dict,
) -> pd.DataFrame:
    """Build trading signals from OHLCV candles."""
    df = candles.copy()
    df["orb_high"] = float("nan")
    df["orb_low"] = float("nan")
    df["orb_ready"] = False
    df["long_signal"] = False
    df["short_signal"] = False
    df["signal_side"] = ""
    return df
''',
}


def start_new_strategy(args: dict[str, Any]) -> None:
    """Create new strategy from template."""
    strategy_name = args.get("strategy")
    if not strategy_name:
        logger.error("Strategy name required. Use --strategy <name>")
        return

    strategy_path = args.get("strategy_path")
    if strategy_path:
        if isinstance(strategy_path, list):
            strategy_path = strategy_path[0]
        strategy_dir = Path(strategy_path)
    else:
        strategy_dir = Path("user_data/strategies")

    if not strategy_dir.is_dir():
        logger.info(f"Creating strategy directory {strategy_dir}")
        strategy_dir.mkdir(parents=True)

    new_path = strategy_dir / f"{strategy_name}.py"

    if new_path.exists():
        logger.error(f"`{new_path}` already exists. Please choose another Strategy Name.")
        return

    template = args.get("template", "full")
    template_content = STRATEGY_TEMPLATES.get(template, STRATEGY_TEMPLATES["full"])

    # Replace placeholder
    template_content = template_content.replace("Custom Strategy", strategy_name)

    new_path.write_text(template_content)
    logger.info(f"Created strategy at `{new_path}`.")


def start_list_strategies(args: dict[str, Any]) -> None:
    """List available strategies."""
    strategy_path = args.get("strategy_path")
    if strategy_path:
        if isinstance(strategy_path, list):
            strategy_path = strategy_path[0]
        strategy_dir = Path(strategy_path)
    else:
        strategy_dir = Path("user_data/strategies")

    if not strategy_dir.is_dir():
        logger.info(f"Strategy directory `{strategy_dir}` does not exist.")
        return

    strategies = list(strategy_dir.glob("*.py"))
    if not strategies:
        logger.info("No strategies found.")
        return

    print(f"Found {len(strategies)} strategy file(s):")
    for s in sorted(strategies):
        print(f"  {s.stem}")
        if args.get("print_one_column"):
            continue
        # Could load and show metadata here