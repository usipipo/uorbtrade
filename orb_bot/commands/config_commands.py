"""
Configuration commands for uorbtrade CLI.
"""

import logging
from pathlib import Path
from typing import Any

from orb_bot.config import load_config

logger = logging.getLogger(__name__)

# Default configuration template
DEFAULT_CONFIG_TEMPLATE = """exchange:
  id: hyperliquid
  symbol: "BTC/USDC:USDC"
  timeframe: "5m"
  default_type: "swap"
  testnet: false
  order_types:
    entry: "limit"
    exit: "limit"
    stoploss: "market"

strategy:
  name: "orb"
  params:
    timezone: "America/New_York"
    range_start: "09:15"
    range_candles: 3
    session_start: "09:30"
    require_bullish_bearish_body: true
    reward_risk: 1.0
    stop_mode: "opposite_range_edge"
    max_trades_per_session: 1

risk:
  risk_per_trade: 0.01
  leverage: 10.0
  max_leverage: 10.0
  taker_fee_rate: 0.0005
  slippage_bps: 2.0
  quantity_step: 0.001
  min_quantity: 0.001
  max_margin_fraction: 0.95

balance:
  initial_equity: 10000.0
  total_balance: 10000.0

backtest:
  initial_equity: 10000.0
  start: null
  end: null
  csv_path: "user_data/data/BTC_USDC_5m.csv"
  output_dir: "user_data/backtest_results"

runtime:
  mode: "paper"
  poll_seconds: 10
  state_path: "user_data/data/paper_state.json"
  log_level: "INFO"

execution:
  retry_wait_seconds: 5
  max_retries: 3
  cancel_open_orders_on_exit: true
  order_types:
    entry: "limit"
    exit: "limit"
    stoploss: "market"

mode:
  trading_mode: "paper"
  market_type: "futures"

telegram:
  enabled: false
  token: ""
  chat_id: ""
  channel_id: ""
"""


def start_create_config(args: dict[str, Any]) -> None:
    """Create new configuration file from template."""
    config_path = Path(args["config"][0]) if isinstance(args["config"], list) else Path(args["config"])
    config_path.parent.mkdir(parents=True, exist_ok=True)

    if config_path.exists():
        if not args.get("reset"):
            logger.error(f"Configuration file `{config_path}` already exists. Use --reset to overwrite.")
            return
        config_path.unlink()

    config_path.write_text(DEFAULT_CONFIG_TEMPLATE)
    logger.info(f"Created configuration file at `{config_path}`.")


def start_show_config(args: dict[str, Any]) -> None:
    """Show combined configuration."""
    config_path = args.get("config", "user_data/config/config.yaml")
    if isinstance(config_path, list):
        config_path = config_path[0]

    cfg = load_config(config_path)
    show_sensitive = args.get("show_sensitive", False)

    import yaml
    config_dict = cfg.raw

    if not show_sensitive:
        if "telegram" in config_dict:
            if "token" in config_dict["telegram"]:
                config_dict["telegram"]["token"] = "***MASKED***"
        if "exchange" in config_dict:
            if "private_key" in config_dict["exchange"]:
                config_dict["exchange"]["private_key"] = "***MASKED***"

    print(yaml.dump(config_dict, default_flow_style=False, sort_keys=False))