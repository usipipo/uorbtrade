"""
Wallet layer — real balance from the connected CCXT exchange.

Mirrors freqtrade's `Wallets` (freqtrade/wallets.py) at a minimal scale:
- Holds a reference to the CCXT exchange instance.
- `get_balance(currency)` calls `exchange.fetch_balance()` and returns
  free/used/total for the requested currency.
- Falls back gracefully when the exchange is not set or credentials are missing.

Callers:
- orb_bot/commands/trade_commands.py: set_exchange(exchange) after
  validate_exchange_connection() so the live trading loop's exchange instance
  is registered for balance queries.
- orb_bot/bot/telegram_bot.py: _cmd_balance() calls get_balance("USDC") to show
  the real wallet balance instead of the static config value.

No existing file serves this purpose: store.py only persists trades to SQLite;
data.py creates the exchange but never exposes balance.

User instruction: "vamos a lo real" — connect /balance to the real wallet
balance in Hyperliquid via CCXT.
"""

from __future__ import annotations

import logging
from typing import Optional

import ccxt

logger = logging.getLogger(__name__)

_exchange: Optional[ccxt.Exchange] = None


def set_exchange(exchange: ccxt.Exchange) -> None:
    """Store the CCXT exchange instance so /balance can query real balances."""
    global _exchange
    _exchange = exchange


def get_balance(currency: str = "USDC") -> dict | None:
    """Fetch real balance for `currency` from the connected exchange.

    Returns a dict with keys `free`, `used`, `total`, or None when the
    exchange is not available or the query fails.
    """
    if _exchange is None:
        return None
    try:
        balance = _exchange.fetch_balance()
        if currency not in balance:
            logger.warning(f"Currency {currency} not found in exchange balance")
            return None
        cur = balance[currency]
        return {
            "free": float(cur.get("free", 0) or 0),
            "used": float(cur.get("used", 0) or 0),
            "total": float(cur.get("total", 0) or 0),
        }
    except Exception as e:
        logger.warning(f"Failed to fetch balance for {currency}: {e}")
        return None
