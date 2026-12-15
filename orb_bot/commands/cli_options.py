"""
CLI options definitions - following Freqtrade pattern.
"""

AVAILABLE_CLI_OPTIONS: dict[str, dict[str, Any]] = {
    "verbosity": {
        "cli": ["-v", "--verbosity"],
        "help": "Verbosity level (0-2)",
        "type": int,
        "choices": [0, 1, 2],
        "default": 1,
    },
    "logfile": {
        "cli": ["--logfile"],
        "help": "Log to file instead of stdout",
        "type": str,
        "default": None,
    },
    "version": {
        "cli": ["-V", "--version"],
        "help": "Show version and exit",
        "action": "store_true",
    },
    "config": {
        "cli": ["-c", "--config"],
        "help": "Configuration file path",
        "type": str,
        "default": "user_data/config/config.yaml",
    },
    "datadir": {
        "cli": ["-d", "--datadir"],
        "help": "Path to data directory",
        "type": str,
        "default": "user_data/data",
    },
    "user_data_dir": {
        "cli": ["--userdir"],
        "help": "Path to userdata directory",
        "type": str,
        "default": "user_data",
    },
    "reset": {
        "cli": ["--reset"],
        "help": "Overwrite existing files",
        "action": "store_true",
    },
    "pairs": {
        "cli": ["-p", "--pairs"],
        "help": "Pairs to download/backtest",
        "type": str,
        "nargs": "+",
        "default": None,
    },
    "exchange": {
        "cli": ["--exchange"],
        "help": "Exchange name (hyperliquid, binance, etc.)",
        "type": str,
        "default": "hyperliquid",
    },
    "timeframes": {
        "cli": ["-t", "--timeframes"],
        "help": "Timeframes to download (e.g., 5m 1h)",
        "type": str,
        "nargs": "+",
        "default": ["5m"],
    },
    "timerange": {
        "cli": ["--timerange"],
        "help": "Timerange for backtest/download (e.g., 20250101-20251231)",
        "type": str,
        "default": None,
    },
    "datadir": {
        "cli": ["-d", "--datadir"],
        "help": "Path to data directory",
        "type": str,
        "default": "user_data/data",
    },
    "erase": {
        "cli": ["--erase"],
        "help": "Erase existing data before download",
        "action": "store_true",
    },
    "dataformat_ohlcv": {
        "cli": ["--data-format-ohlcv"],
        "help": "OHLCV data format (csv, json, feather, parquet)",
        "type": str,
        "default": "csv",
        "choices": ["csv", "json", "feather", "parquet"],
    },
    "dry_run": {
        "cli": ["--dry-run"],
        "help": "Force dry-run mode (no real orders). Cannot disable dry_run from CLI.",
        "action": "store_true",
    },
    "csv": {
        "cli": ["--csv"],
        "help": "CSV file for backtest",
        "type": str,
        "default": None,
    },
    "all_pairs": {
        "cli": ["--all-pairs"],
        "help": "Run backtest for all pairs in exchange.pair_whitelist",
        "action": "store_true",
    },
    "strategy": {
        "cli": ["-s", "--strategy"],
        "help": "Strategy name to use",
        "type": str,
        "default": None,
    },
    "strategy_path": {
        "cli": ["--strategy-path"],
        "help": "Path to strategy file",
        "type": str,
        "default": None,
    },
    "export": {
        "cli": ["--export"],
        "help": "Export backtest results",
        "action": "store_true",
    },
    "exportfilename": {
        "cli": ["--export-filename"],
        "help": "Export filename",
        "type": str,
        "default": None,
    },
    "exportdirectory": {
        "cli": ["--export-directory"],
        "help": "Export directory",
        "type": str,
        "default": "user_data/backtest_results",
    },
    "show_sensitive": {
        "cli": ["--show-sensitive"],
        "help": "Show sensitive config values",
        "action": "store_true",
    },
    "template": {
        "cli": ["--template"],
        "help": "Strategy template to use",
        "type": str,
        "default": "full",
        "choices": ["full", "minimal"],
    },
    "print_one_column": {
        "cli": ["--one-column"],
        "help": "Print in one column",
        "action": "store_true",
    },
}