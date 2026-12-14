#!/usr/bin/env python3
"""
Main entry point for uorbtrade CLI.
"""

import logging
import sys


from orb_bot import __version__
from orb_bot.commands import Arguments
from orb_bot.constants import DOCS_LINK
from orb_bot.exceptions import ConfigurationError, OperationalException
from orb_bot.logging_config import setup_project_logger
from orb_bot.system import asyncio_setup, print_version_info
from orb_bot import initialize_bot, shutdown_bot


logger = logging.getLogger("uorbtrade")


def main(sysargv: list[str] | None = None) -> None:
    """
    Main entry point - initiate the bot and start the CLI.
    """
    return_code: int | None = None
    try:
        asyncio_setup()

        # Parse CLI first so we know verbosity (freqtrade: setup_logging_pre
        # runs early, then reconfigures with verbosity after parsing).
        arguments = Arguments(sysargv)
        args = arguments.get_parsed_arg()

        # Configure project logging (stderr → captured by systemd journal/log files)
        verbosity = int(args.get("verbosity", 1))
        setup_project_logger(name="orb_bot", log_file="user_data/logs/orb_bot.log", verbosity=verbosity)

        # Initialize bot (validates exchange, starts Telegram if enabled)
        # Skip initialization for version command
        if not (args.get("version") or args.get("version_main")):
            initialize_bot()

        # Call subcommand
        if args.get("version") or args.get("version_main"):
            print_version_info()
            return_code = 0
        elif "func" in args:
            logger.info(f"uorbtrade {__version__}")
            return_code = args["func"](args)
        else:
            # No subcommand was issued
            raise OperationalException(
                "Usage of uorbtrade requires a subcommand to be specified.\n"
                "To run a backtest: `uorbtrade backtest [options...]`\n"
                "To download data: `uorbtrade download-data [options...]`\n"
                "To create config: `uorbtrade create-config [options...]`\n"
                "To see the full list of options available, please use "
                "`uorbtrade --help` or `uorbtrade <command> --help`."
            )

    except KeyboardInterrupt:
        logger.info("SIGINT received, aborting ...")
        return_code = 130
    except ConfigurationError as e:
        logger.error(
            f"Configuration error: {e}\n"
            f"Please make sure to review the documentation at {DOCS_LINK}."
        )
    except OperationalException as e:
        logger.error(str(e))
        return_code = 2
    except Exception:
        logger.exception("Fatal exception!")
        return_code = 1
    finally:
        shutdown_bot()
        sys.exit(return_code)


if __name__ == "__main__":
    main()