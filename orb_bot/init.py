from __future__ import annotations

import logging
import threading
from typing import Optional

from orb_bot.config import Config, load_config
from orb_bot.data import validate_exchange_connection
from orb_bot.bot.telegram_bot import run_telegram_bot

logger = logging.getLogger(__name__)

# Global reference to the telegram bot thread for cleanup
_telegram_thread: Optional[threading.Thread] = None


def initialize_bot(config: Config | None = None, config_path: str = "user_data/config/config.yaml") -> None:
    """
    Initialize the bot on startup - validates exchange connection and starts Telegram bot if enabled.

    This mirrors freqtrade's initialization sequence:
    1. Validate exchange connection
    2. Initialize Telegram bot if configured and enabled
    """
    global _telegram_thread

    if config is None:
        config = load_config(config_path)

    # 1. Validate exchange connection (like freqtrade's ExchangeResolver.load_exchange)
    logger.info("Validating exchange connection...")
    try:
        exchange = validate_exchange_connection(config.raw)
        logger.info(f"Exchange '{exchange.name}' connection validated")
    except Exception as e:
        logger.error(f"Exchange validation failed: {e}")
        raise RuntimeError(f"Exchange validation failed: {e}") from e

    # 2. Initialize Telegram bot if enabled (like freqtrade's RPCManager initialization)
    telegram_cfg = config.raw.get("telegram", {})
    if telegram_cfg.get("enabled", False):
        token = telegram_cfg.get("token")
        chat_id = telegram_cfg.get("chat_id")
        if not token or token == "YOUR_TELEGRAM_BOT_TOKEN_HERE":
            logger.warning("Telegram enabled but no token configured — skipping Telegram bot startup")
        elif not chat_id:
            logger.warning("Telegram enabled but no chat_id configured — skipping Telegram bot startup")
        else:
            logger.info("Starting Telegram bot in background...")
            _telegram_thread = threading.Thread(target=run_telegram_bot, name="TelegramBot", daemon=True)
            _telegram_thread.start()
            logger.info("Telegram bot started in background thread")
    else:
        logger.info("Telegram bot not enabled in config — skipping")


def shutdown_bot() -> None:
    """Cleanup on shutdown."""
    global _telegram_thread
    if _telegram_thread and _telegram_thread.is_alive():
        logger.info("Shutting down Telegram bot...")
        # Note: run_telegram_bot uses run_polling() which handles its own shutdown
        # The daemon thread will be terminated when main process exits
        _telegram_thread = None