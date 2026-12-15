"""
Argument manager for uorbtrade CLI.
"""

from argparse import ArgumentParser, Namespace
from pathlib import Path
from typing import Any

from orb_bot.commands.cli_options import AVAILABLE_CLI_OPTIONS
from orb_bot.commands.config_commands import start_create_config, start_show_config
from orb_bot.commands.data_commands import start_download_data, start_list_data
from orb_bot.commands.deploy_commands import start_create_userdir
from orb_bot.commands.backtest_commands import start_backtest
from orb_bot.commands.trade_commands import start_trade
from orb_bot.commands.strategy_commands import start_new_strategy, start_list_strategies

# Default paths
DEFAULT_CONFIG = "user_data/config/config.yaml"
DEFAULT_DATADIR = "user_data/data"
DEFAULT_USERDIR = "user_data"

ARGS_COMMON = [
    "verbosity",
    "logfile",
    "version",
    "config",
    "datadir",
    "user_data_dir",
]

ARGS_CREATE_CONFIG = ["config"]

ARGS_CREATE_USERDIR = ["user_data_dir", "reset"]

ARGS_DOWNLOAD_DATA = [
    "pairs",
    "exchange",
    "timeframes",
    "timerange",
    "datadir",
    "erase",
    "dataformat_ohlcv",
]

ARGS_LIST_DATA = [
    "exchange",
    "datadir",
    "dataformat_ohlcv",
    "pairs",
    "show_timerange",
]

ARGS_BACKTEST = [
    "config",
    "csv",
    "all_pairs",
    "strategy",
    "strategy_path",
    "timerange",
    "export",
    "exportfilename",
    "exportdirectory",
]

ARGS_SHOW_CONFIG = ["config", "show_sensitive"]

ARGS_NEW_STRATEGY = ["strategy", "strategy_path", "template"]

ARGS_LIST_STRATEGIES = ["strategy_path", "print_one_column"]

ARGS_TRADE = ["config", "dry_run"]


class Arguments:
    """
    Argument manager class - parses CLI arguments and dispatches to commands.
    Following Freqtrade's Arguments pattern.
    """

    def __init__(self, sysargv: list[str] | None = None):
        self._parser = ArgumentParser(
            prog="uorbtrade",
            description="BTC/USDC Hyperliquid ORB Trading Bot",
            add_help=True,
        )
        self._subparsers = self._parser.add_subparsers(dest="command", required=False)
        self._build_all_args()
        self._args = self._parser.parse_args(sysargv)

    def _build_all_args(self):
        """Build all CLI arguments and subcommands."""
        # Common options
        self._add_common_options(self._parser)

        # Subcommands
        # create-config
        create_config_cmd = self._subparsers.add_parser(
            "create-config",
            help="Create new configuration file from template",
        )
        create_config_cmd.set_defaults(func=start_create_config)
        self._add_arguments(ARGS_CREATE_CONFIG, create_config_cmd)

        # show-config
        show_config_cmd = self._subparsers.add_parser(
            "show-config",
            help="Show combined configuration",
        )
        show_config_cmd.set_defaults(func=start_show_config)
        self._add_arguments(ARGS_SHOW_CONFIG, show_config_cmd)

        # create-userdir
        create_userdir_cmd = self._subparsers.add_parser(
            "create-userdir",
            help="Create user_data directory structure",
        )
        create_userdir_cmd.set_defaults(func=start_create_userdir)
        self._add_arguments(ARGS_CREATE_USERDIR, create_userdir_cmd)

        # download-data
        download_data_cmd = self._subparsers.add_parser(
            "download-data",
            help="Download historical OHLCV data from exchange",
        )
        download_data_cmd.set_defaults(func=start_download_data)
        self._add_arguments(ARGS_DOWNLOAD_DATA, download_data_cmd)

        # list-data
        list_data_cmd = self._subparsers.add_parser(
            "list-data",
            help="List available historical data",
        )
        list_data_cmd.set_defaults(func=start_list_data)
        self._add_arguments(ARGS_LIST_DATA, list_data_cmd)

        # backtest
        backtest_cmd = self._subparsers.add_parser(
            "backtest",
            help="Run event-driven ORB backtest",
        )
        backtest_cmd.set_defaults(func=start_backtest)
        self._add_arguments(ARGS_BACKTEST, backtest_cmd)

        # trade (continuous paper/live loop) — 'run' is an alias
        trade_cmd = self._subparsers.add_parser(
            "trade",
            help="Continuous trading loop (paper or live)",
        )
        trade_cmd.set_defaults(func=start_trade)
        self._add_arguments(ARGS_TRADE, trade_cmd)

        run_cmd = self._subparsers.add_parser(
            "run",
            help="Alias for 'trade' — continuous trading loop",
        )
        run_cmd.set_defaults(func=start_trade)
        self._add_arguments(ARGS_TRADE, run_cmd)

        # new-strategy
        new_strategy_cmd = self._subparsers.add_parser(
            "new-strategy",
            help="Create new strategy from template",
        )
        new_strategy_cmd.set_defaults(func=start_new_strategy)
        self._add_arguments(ARGS_NEW_STRATEGY, new_strategy_cmd)

        # list-strategies
        list_strategies_cmd = self._subparsers.add_parser(
            "list-strategies",
            help="List available strategies",
        )
        list_strategies_cmd.set_defaults(func=start_list_strategies)
        self._add_arguments(ARGS_LIST_STRATEGIES, list_strategies_cmd)

    def _add_arguments(self, arglist: list[str], parser: ArgumentParser):
        """Add arguments from AVAILABLE_CLI_OPTIONS to parser."""
        for arg_name in arglist:
            if arg_name in AVAILABLE_CLI_OPTIONS:
                option = AVAILABLE_CLI_OPTIONS[arg_name]
                cli = option.get("cli", [f"--{arg_name.replace('_', '-')}"])
                kwargs = {k: v for k, v in option.items() if k != "cli"}
                parser.add_argument(*cli, **kwargs)
            else:
                # Default argument
                parser.add_argument(f"--{arg_name.replace('_', '-')}", dest=arg_name)

    def _add_common_options(self, parser: ArgumentParser):
        """Add common options to parser."""
        for arg_name in ARGS_COMMON:
            if arg_name in AVAILABLE_CLI_OPTIONS:
                option = AVAILABLE_CLI_OPTIONS[arg_name]
                cli = option.get("cli", [f"--{arg_name.replace('_', '-')}"])
                kwargs = {k: v for k, v in option.items() if k != "cli"}
                parser.add_argument(*cli, **kwargs)

    def get_parsed_arg(self) -> dict[str, Any]:
        """Return parsed arguments as dict."""
        if self._args is None:
            return {}
        return vars(self._args)


def parse_args(sysargv: list[str] | None = None) -> dict[str, Any]:
    """Parse arguments and return dict."""
    return Arguments(sysargv).get_parsed_arg()