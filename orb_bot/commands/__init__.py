"""
Commands package for uorbtrade CLI.
"""
from orb_bot.commands.arguments import Arguments
from orb_bot.commands.config_commands import (
    start_create_config,
    start_show_config,
)
from orb_bot.commands.data_commands import (
    start_download_data,
    start_list_data,
)
from orb_bot.commands.deploy_commands import (
    start_create_userdir,
)
from orb_bot.commands.backtest_commands import (
    start_backtest,
)
from orb_bot.commands.trade_commands import (
    start_trade,
)
from orb_bot.commands.strategy_commands import (
    start_new_strategy,
    start_list_strategies,
)

__all__ = [
    "Arguments",
    "start_create_config",
    "start_show_config",
    "start_download_data",
    "start_list_data",
    "start_create_userdir",
    "start_backtest",
    "start_trade",
    "start_new_strategy",
    "start_list_strategies",
]