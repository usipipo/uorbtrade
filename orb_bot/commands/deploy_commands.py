"""
Deploy/create user directory commands for uorbtrade CLI.
"""

import logging
import sys
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


def start_create_userdir(args: dict[str, Any]) -> None:
    """Create user_data directory structure."""
    user_data_dir = args.get("user_data_dir") or args.get("userdir")
    if isinstance(user_data_dir, list):
        user_data_dir = user_data_dir[0] if user_data_dir else None

    if not user_data_dir:
        logger.error("`create-userdir` requires --userdir to be set.")
        sys.exit(1)

    userdir = Path(user_data_dir)
    create_userdata_dir(userdir, create_dir=True)
    copy_sample_files(userdir, overwrite=args.get("reset", False))
    logger.info(f"Created user directory at `{userdir}`.")


def create_userdata_dir(userdir: Path, create_dir: bool = False) -> Path:
    """Create user data directory structure."""
    if create_dir:
        userdir.mkdir(parents=True, exist_ok=True)

    # Create subdirectories
    subdirs = [
        "data",
        "backtest_results",
        "logs",
        "strategies",
        "hyperopts",
    ]
    for subdir in subdirs:
        (userdir / subdir).mkdir(parents=True, exist_ok=True)

    return userdir


def copy_sample_files(userdir: Path, overwrite: bool = False) -> None:
    """Copy sample configuration files to user directory."""
    config_dir = userdir / "config"
    config_dir.mkdir(parents=True, exist_ok=True)

    config_file = config_dir / "config.yaml"
    if not config_file.exists() or overwrite:
        # Import here to avoid circular import
        from orb_bot.commands.config_commands import DEFAULT_CONFIG_TEMPLATE
        config_file.write_text(DEFAULT_CONFIG_TEMPLATE)
        logger.info(f"Created sample config at `{config_file}`")

    # Create example env file
    env_file = userdir / ".env.example"
    if not env_file.exists() or overwrite:
        env_content = """# Public market-data access does not require credentials.
# Keep secrets out of config files and never commit .env.
# Copy to .env and fill in your values.

# Telegram bot
UORBTRADE__TELEGRAM__TOKEN=123456789:AAExampleTokenHereReplaceWithRealOne
UORBTRADE__TELEGRAM__CHAT_ID=123456789
UORBTRADE__TELEGRAM__CHANNEL_ID=-1001234567890

# Hyperliquid exchange
UORBTRADE__EXCHANGE__PRIVATE_KEY=0x0000000000000000000000000000000000000000000000000000000000000000
UORBTRADE__EXCHANGE__WALLET_ADDRESS=0x0000000000000000000000000000000000000000
"""
        env_file.write_text(env_content)
        logger.info(f"Created example env file at `{env_file}`")