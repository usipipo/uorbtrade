from __future__ import annotations

import logging
import asyncio
import os
from datetime import datetime
from typing import Optional, Dict, Any, List

from telegram import Update, Bot
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    filters,
    ContextTypes,
    ConversationHandler,
)

from orb_bot.config import load_config
from orb_bot.store import (
    save_trade,
    save_run,
    save_report,
    get_performance_summary,
)
from orb_bot.bot.backtest import run_backtest, compute_metrics
from orb_bot.data import load_csv
from orb_bot.report import save_trade_reports, _period_report

logger = logging.getLogger(__name__)

# Estados para ConversationHandler (si se necesita en el futuro)
# PORAHora usamos variables globales simples


# ---------------------------------------------------------------------------
# Configuración y bootstrap
# ---------------------------------------------------------------------------

def _get_bot_token() -> Optional[str]:
    """Lee el token de Telegram desde config o entorno."""
    cfg = load_config()
    token = cfg.telegram_token
    if not token or token == "YOUR_TELEGRAM_BOT_TOKEN_HERE":
        token = os.environ.get("ORB_TELEGRAM_TOKEN")
    return token


# ---------------------------------------------------------------------------
# Estado interno (in‑process, simple para un solo usuario)
# ---------------------------------------------------------------------------

_trading_paused: bool = False
_max_trades: int = 1  # ORB: una trade por sesión

# Configuración de canal - leído desde config
def _get_channel_id() -> str:
    """Obtiene el channel_id desde config."""
    cfg = load_config()
    return cfg.raw.get("telegram", {}).get("channel_id", "")


# ---------------------------------------------------------------------------
# Helper: ejecutar en el event loop
# ---------------------------------------------------------------------------

def _run_sync(coro):
    """Ejecuta una coroutine en el event loop por defecto."""
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    return loop.run_until_complete(coro)


# ---------------------------------------------------------------------------
# Plantillas de mensajes (pure functions — sin AIogram)
# ---------------------------------------------------------------------------

def _cmd_start() -> str:
    """Devuelve el mensaje de bienvenida /start."""
    return (
        "🟢 *ORB Bot Started*\n\n"
        "This bot runs an Opening Range Breakout strategy for BTC/USDC\n"
        "on Hyperliquid. All operations are currently in *paper/trade* mode.\n\n"
        "Use /status to see current state, /pause to pause entries,\n"
        "/stop to stop completely."
    )


def _cmd_status() -> str:
    """Devuelve el estado actual del bot."""
    cfg = load_config()
    mode = cfg.runtime["mode"]
    trading_mode = cfg.mode.get("trading_mode", "paper")
    market_type = cfg.mode.get("market_type", "futures")
    return (
        f"📊 *ORB Bot Status*\n\n"
        f"Mode: `{mode}`\n"
        f"Trading mode: `{trading_mode}`\n"
        f"Market type: `{market_type}`\n"
        f"Max trades per session: {_max_trades}\n"
        f"Paused: {'Yes' if _trading_paused else 'No'}\n"
        f"Database: `user_data/data/uorbtrade.db`\n"
        f"Reports: `user_data/backtest_results/`"
    )


def _cmd_pause() -> str:
    """Pausa/reanuda entradas de trade."""
    global _trading_paused
    _trading_paused = not _trading_paused
    status = "paused" if _trading_paused else "resumed"
    return f"⏸️ Trading *{status}*. New entries will {'be blocked' if _trading_paused else 'be allowed'}."


def _cmd_stop() -> str:
    """Detiene el bot completamente."""
    global _trading_paused
    _trading_paused = True
    return (
        "🛑 *ORB Bot Stopped*\n\n"
        "The bot has been stopped. No new trades will be entered.\n"
        "Use /start to restart in paper mode."
    )


def _cmd_stopentry() -> str:
    """Detiene nuevas entradas pero maneja trades abiertos gracefully."""
    global _trading_paused
    _trading_paused = True
    return (
        "🛑 *Entry stopped*.\n"
        "New signals will be ignored. Open trades will remain open "
        "until their SL/TP is hit or session close."
    )


def _cmd_forceexit(trade_id: str = "all") -> str:
    """Fuerza salir un trade (o todos)."""
    return (
        f"⚡ *Force exit*{' all trades' if trade_id == 'all' else f' trade {trade_id}'} "
        "command received. "
        "ORB bot tracks trades in SQLite; use /status to verify."
    )


def _cmd_whitelist(pairs: str = "") -> str:
    """Show or update whitelist (ORB doesn't use whitelist—informative)."""
    cfg = load_config()
    return (
        "ℹ️ ORB bot does not use a whitelist.\n"
        "All symbols in the config are traded.\n"
        f"Current symbol: `{cfg.exchange.get('symbol', 'BTC/USDC:USDC')}`"
    )


def _cmd_blacklist(pair: str = "") -> str:
    """Manage blacklist (ORB doesn't use blacklist—informative)."""
    return (
        "ℹ️ ORB bot does not use a blacklist.\n"
        "All signals from the ORB strategy are acted upon."
    )


def _cmd_reload_config() -> str:
    """Recarga configuración (no-op en este setup simple)."""
    return "♻️ Configuration reload requested. (Config is read on startup.)"


def _cmd_balance(full: bool = False) -> str:
    """Show bot managed balance."""
    cfg = load_config()
    initial = cfg.backtest["initial_equity"]
    if full:
        return (
            f"💰 *ORB Bot Balance (Full)*\n\n"
            f"Initial equity: `{initial} USDC`\n"
            f"Current equity (last backtest): not available in real-time.\n"
            f"SQLite DB at: `user_data/data/uorbtrade.db`"
        )
    return (
        f"💰 *ORB Bot Balance*\n\n"
        f"Initial equity: `{initial} USDC`\n"
        f"Mode: `{cfg.runtime['mode']}`"
    )


def _format_trade_ticket(
    side: str,
    entry_price: float,
    exit_price: float | None,
    pnl: float,
    pnl_pct: float | None,
    timestamp: str,
    reason: str = "",
    is_open: bool = True,
    symbol: str = "BTC/USDC:USDC",
) -> str:
    """Formatea un trade ticket para Telegram.

    is_open=True  → entry ticket
    is_open=False → exit ticket
    """
    side_emoji = "🟢" if side == "long" else "🔴"
    side_txt = "LONG" if side == "long" else "SHORT"

    emoji = "🟢" if is_open else "🔴"
    header = f"{emoji} *ORB {'ENTRY' if is_open else 'EXIT'}*\n"

    fields = [
        f"*Symbol:* `{symbol}`",
        f"*Side:* {side_txt}",
        f"*Direction:* {side_emoji}",
    ]

    if not is_open and exit_price is not None:
        fields.append(f"*Exit Price:* `{exit_price:.4f}`")
    if pnl_pct is not None:
        pnl_label = f"*PnL:* `{pnl:.3f} USDC` ({pnl_pct:.2f}%)"
        fields.append(pnl_label)
    fields.append(f"*Time:* `{timestamp}`")
    if reason:
        fields.append(f"*Reason:* {reason}")

    return header + "\n".join(fields)


# ---------------------------------------------------------------------------
# Command handlers (pure functions — no AIogram dependencies)
# Estos son callbacks que reciben (update, context) de PTB
# ---------------------------------------------------------------------------

async def cmd_start_handler(update: Update, context):
    """Handler para /start."""
    await update.message.reply_text(_cmd_start(), parse_mode="Markdown")


async def cmd_status_handler(update: Update, context):
    """Handler para /status."""
    await update.message.reply_text(_cmd_status(), parse_mode="Markdown")


async def cmd_pause_handler(update: Update, context):
    """Handler para /pause."""
    await update.message.reply_text(_cmd_pause(), parse_mode="Markdown")


async def cmd_stop_handler(update: Update, context):
    """Handler para /stop."""
    await update.message.reply_text(_cmd_stop(), parse_mode="Markdown")


async def cmd_stopentry_handler(update: Update, context):
    """Handler para /stopentry."""
    await update.message.reply_text(_cmd_stopentry(), parse_mode="Markdown")


async def cmd_forceexit_handler(update: Update, context, trade_id: str = "all"):
    """Handler para /forceexit (y /fx)."""
    await update.message.reply_text(_cmd_forceexit(trade_id), parse_mode="Markdown")


async def cmd_whitelist_handler(update: Update, context):
    """Handler para /whitelist."""
    await update.message.reply_text(_cmd_whitelist(), parse_mode="Markdown")


async def cmd_blacklist_handler(update: Update, context):
    """Handler para /blacklist."""
    await update.message.reply_text(_cmd_blacklist(), parse_mode="Markdown")


async def cmd_reload_config_handler(update: Update, context):
    """Handler para /reload_config."""
    await update.message.reply_text(_cmd_reload_config(), parse_mode="Markdown")


async def cmd_balance_handler(update: Update, context):
    """Handler para /balance (y /balancefull)."""
    full = context.args and context.args[0] == "full"
    await update.message.reply_text(_cmd_balance(full), parse_mode="Markdown")


async def cmd_unknown_handler(update: Update, context):
    """Handler para comandos desconocidos."""
    await update.message.reply_text(
        "ℹ️ Unknown command. Use /help to see available commands.",
        parse_mode="Markdown",
    )


# ---------------------------------------------------------------------------
# Helper: publicar trade ticket a canal de Telegram
# ---------------------------------------------------------------------------

async def _publish_trade_to_channel(
    bot: Bot,
    channel_id: str,
    trade_data: Dict[str, Any],
    is_open: bool = True,
):
    """Publica un trade ticket a un canal de Telegram.

    Args:
        bot: Bot instance de PTB
        channel_id: Target channel ID (e.g., -1001234567890)
        trade_data: Dict con información del trade
        is_open: True para entry ticket, False para exit ticket
    """
    if not channel_id:
        logger.debug("No channel configured — skipping trade publish")
        return

    ticket_text = _format_trade_ticket(
        side=trade_data.get("side", "long"),
        entry_price=trade_data.get("entry", 0.0),
        exit_price=trade_data.get("exit") if not is_open else None,
        pnl=trade_data.get("net_pnl_usdc", 0.0),
        pnl_pct=trade_data.get("win_rate_pct", 0.0) if not is_open else None,
        timestamp=trade_data.get("exit_time_utc", datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")),
        reason=trade_data.get("exit_reason", "") if not is_open else "",
        is_open=is_open,
    )

    try:
        await bot.send_message(chat_id=channel_id, text=ticket_text, parse_mode="Markdown")
        logger.info(f"Trade {'open' if is_open else 'exit'} ticket published to channel {channel_id}")
    except Exception as e:
        logger.error(f"Failed to publish trade ticket to channel {channel_id}: {e}")


# ---------------------------------------------------------------------------
# Función principal: iniciar el bot Telegram
# ---------------------------------------------------------------------------

def run_telegram_bot():
    """Inicia el bot Telegram polling loop (bloqueante)."""
    token = _get_bot_token()
    if not token or token == "YOUR_TELEGRAM_BOT_TOKEN_HERE":
        print("⚠️ Telegram bot no iniciado: no hay token configurado.")
        print(
            "Set ORB_TELEGRAM_TOKEN env var o añade token a user_data/config/config.yaml"
        )
        print("También set telegram:channel_id en config.yaml para habilitar publicación en canal.")
        return

    print("🤖 Starting ORB Telegram bot...")
    try:
        application = ApplicationBuilder().token(token).build()

        # Register command handlers
        application.add_handler(CommandHandler("start", cmd_start_handler))
        application.add_handler(CommandHandler("status", cmd_status_handler))
        application.add_handler(CommandHandler("pause", cmd_pause_handler))
        application.add_handler(CommandHandler("stop", cmd_stop_handler))
        application.add_handler(CommandHandler("stopentry", cmd_stopentry_handler))
        application.add_handler(CommandHandler("forceexit", cmd_forceexit_handler))
        application.add_handler(CommandHandler("fx", cmd_forceexit_handler))
        application.add_handler(CommandHandler("whitelist", cmd_whitelist_handler))
        application.add_handler(CommandHandler("blacklist", cmd_blacklist_handler))
        application.add_handler(CommandHandler("reload_config", cmd_reload_config_handler))
        application.add_handler(CommandHandler("balance", cmd_balance_handler))
        application.add_handler(CommandHandler("balancefull", cmd_balance_handler))
        application.add_handler(MessageHandler(filters.COMMAND, cmd_unknown_handler))

        # Iniciar polling (bloqueante)
        application.run_polling(skip_updates=True)
    except KeyboardInterrupt:
        print("🛑 Telegram bot stopped.")
    except Exception as e:
        print(f"❌ Error starting Telegram bot: {e}")
        raise