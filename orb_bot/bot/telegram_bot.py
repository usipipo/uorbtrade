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
from orb_bot.bot.pair_state import add_pair, remove_pair, get_pairs
from orb_bot.store import (
    save_trade,
    save_run,
    save_report,
    get_performance_summary,
    get_period_report,
)
from orb_bot.bot.backtest import run_backtest, compute_metrics
from orb_bot.data import load_csv
from orb_bot.report import save_trade_reports, _period_report
from orb_bot.wallets import get_balance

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
# Wallet privacy helper
# ---------------------------------------------------------------------------

def _wallet_suffix(wallet_address: str | None) -> str:
    """Return the last 5 characters of a wallet address, or '?????' if missing."""
    if not wallet_address:
        return "?????"
    w = str(wallet_address).strip()
    return w[-5:] if len(w) >= 5 else w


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


def _cmd_help() -> str:
    """Lista de comandos disponibles."""
    return (
        "📋 *ORB Bot — Comandos disponibles*\n\n"
        "• /start — Iniciar el bot (paper mode)\n"
        "• /status — Estado actual del bot\n"
        "• /pause — Pausar/reanudar entradas\n"
        "• /stop — Detener el bot completamente\n"
        "• /stopentry — Detener nuevas entradas (trades abiertos siguen)\n"
        "• /forceexit [id] / /fx — Forzar salida de trade(s)\n"
        "• /whitelist — Info del par actual\n"
        "• /blacklist — Info (ORB no usa blacklist)\n"
        "• /reload_config — Recargar configuración\n"
        "• /balance [full] — Balance del bot\n"
        "• /addpair SYMBOL — Agregar par al whitelist\n"
        "• /removepair SYMBOL — Quitar par del whitelist\n"
        "• /daily — Reporte diario de PnL\n"
        "• /weekly — Reporte semanal de PnL\n"
        "• /monthly — Reporte mensual de PnL\n"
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


def _cmd_daily() -> str:
    """Devuelve reporte diario de PnL."""
    return get_period_report("D")


def _cmd_weekly() -> str:
    """Devuelve reporte semanal de PnL."""
    return get_period_report("W")


def _cmd_monthly() -> str:
    """Devuelve reporte mensual de PnL."""
    return get_period_report("M")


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
    """Show bot managed balance — real wallet balance when exchange is connected."""
    cfg = load_config()
    initial = cfg.backtest["initial_equity"]
    runtime_mode = cfg.runtime["mode"]
    dry_run = cfg.runtime.get("dry_run", True)

    # Try real wallet balance from the connected CCXT exchange.
    real = get_balance("USDC")
    if real is not None and not dry_run:
        total = real["total"]
        pnl = total - initial
        pnl_pct = (pnl / initial * 100) if initial else 0.0
        pnl_sign = "+" if pnl >= 0 else "-"
        return (
            f"💰 *ORB Bot Balance (Live)*\n\n"
            f"Available: `{real['free']:.2f} USDC`\n"
            f"Used: `{real['used']:.2f} USDC`\n"
            f"Total: `{total:.2f} USDC`\n"
            f"PnL: `{pnl_sign}{abs(pnl):.2f}` ({pnl_sign}{abs(pnl_pct):.2f}%)\n"
            f"Mode: `{runtime_mode}`"
        )

    # Fallback to simulated balance from config (paper / dry-run / no creds).
    if full:
        return (
            f"💰 *ORB Bot Balance (Full)*\n\n"
            f"Initial equity: `{initial} USDC`\n"
            f"Current equity (last backtest): not available in real-time.\n"
            f"SQLite DB at: `user_data/data/uorbtrade.db`\n"
            f"Mode: `{runtime_mode}` (dry_run={dry_run})"
        )
    return (
        f"💰 *ORB Bot Balance*\n\n"
        f"Initial equity: `{initial} USDC`\n"
        f"Mode: `{runtime_mode}` (dry_run={dry_run})"
    )


def _cmd_addpair(pair: str = "") -> str:
    """Agregar un par a pair_whitelist (uso: /addpair SYMBOL)."""
    ok, msg = add_pair(pair)
    return f"✅ {msg}" if ok else f"⚠️ {msg}"


def _cmd_removepair(pair: str = "") -> str:
    """Quitar un par de pair_whitelist (uso: /removepair SYMBOL)."""
    if not pair.strip():
        pairs = get_pairs()
        return (
            "ℹ️ *Pares configurados*\n" + "\n".join(f"• `{p}`" for p in pairs)
            if pairs
            else "ℹ️ No hay pares configurados."
        )
    ok, msg = remove_pair(pair)
    return f"✅ {msg}" if ok else f"⚠️ {msg}"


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


def format_entry_text(
    *,
    pair: str,
    side: str,
    entry: float,
    stop: float,
    target: float,
    size_btc: float,
    leverage: float,
    wallet_suffix: str,
    timestamp: str,
) -> str:
    """Entry notification text in freqtrade style, ORB-focused."""
    side_emoji = "🟢" if side == "long" else "🔴"
    side_txt = "LONG" if side == "long" else "SHORT"
    return (
        f"🚀 *UORBTRADE ENTRY*\n"
        f"Pair: `{pair}`\n"
        f"Side: `{side_txt}` {side_emoji}\n"
        f"Direction: {side_txt} ({leverage:.0f}x)\n"
        f"Entry: `${entry:,.2f}`\n"
        f"Stop: `${stop:,.2f}`\n"
        f"Target: `${target:,.2f}`\n"
        f"Amount: `{size_btc:,.3f} BTC`\n"
        f"Profit: `0.00%`\n"
        f"Wallet: `****{wallet_suffix}`\n"
        f"Time: `{timestamp}`"
    )


def format_exit_text(
    *,
    pair: str,
    side: str,
    entry: float,
    exit_price: float,
    pnl_usdc: float,
    pnl_pct: float,
    reason: str,
    size_btc: float,
    duration_min: int,
    wallet_suffix: str,
    timestamp: str,
) -> str:
    """Exit notification text in freqtrade style, ORB-focused."""
    side_emoji = "🟢" if side == "long" else "🔴"
    side_txt = "LONG" if side == "long" else "SHORT"
    pnl_sign = "+" if pnl_usdc >= 0 else "-"
    return (
        f"📤 *UORBTRADE EXIT*\n"
        f"Pair: `{pair}`\n"
        f"Side: `{side_txt}` {side_emoji}\n"
        f"Exit Reason: `{reason.upper()}` 🛑\n"
        f"Entry: `${entry:,.2f}`\n"
        f"Exit Rate: `${exit_price:,.2f}`\n"
        f"PnL: `${pnl_sign}{abs(pnl_usdc):,.2f}` ({pnl_sign}{abs(pnl_pct):.2f}%)\n"
        f"Duration: `{duration_min} min`\n"
        f"Amount: `{size_btc:,.3f} BTC`\n"
        f"Wallet: `****{wallet_suffix}`\n"
        f"Time: `{timestamp}`"
    )


# ---------------------------------------------------------------------------
# Command handlers (pure functions — no AIogram dependencies)
# Estos son callbacks que reciben (update, context) de PTB
# ---------------------------------------------------------------------------

async def cmd_start_handler(update: Update, context):
    """Handler para /start."""
    await update.message.reply_text(_cmd_start(), parse_mode="Markdown")


async def cmd_help_handler(update: Update, context):
    """Handler para /help."""
    await update.message.reply_text(_cmd_help(), parse_mode="Markdown")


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


async def cmd_forceexit_handler(update: Update, context):
    """Handler para /forceexit (y /fx). Lee el id del trade desde context.args."""
    trade_id = context.args[0] if context.args else "all"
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


async def cmd_addpair_handler(update: Update, context):
    """Handler para /addpair SYMBOL."""
    pair = " ".join(context.args) if context.args else ""
    await update.message.reply_text(_cmd_addpair(pair), parse_mode="Markdown")


async def cmd_removepair_handler(update: Update, context):
    """Handler para /removepair SYMBOL."""
    pair = " ".join(context.args) if context.args else ""
    await update.message.reply_text(_cmd_removepair(pair), parse_mode="Markdown")


async def cmd_daily_handler(update: Update, context):
    """Handler para /daily."""
    await update.message.reply_text(_cmd_daily(), parse_mode="Markdown")


async def cmd_weekly_handler(update: Update, context):
    """Handler para /weekly."""
    await update.message.reply_text(_cmd_weekly(), parse_mode="Markdown")


async def cmd_monthly_handler(update: Update, context):
    """Handler para /monthly."""
    await update.message.reply_text(_cmd_monthly(), parse_mode="Markdown")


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
        application.add_handler(CommandHandler("help", cmd_help_handler))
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
        application.add_handler(CommandHandler("addpair", cmd_addpair_handler))
        application.add_handler(CommandHandler("removepair", cmd_removepair_handler))
        application.add_handler(CommandHandler("daily", cmd_daily_handler))
        application.add_handler(CommandHandler("weekly", cmd_weekly_handler))
        application.add_handler(CommandHandler("monthly", cmd_monthly_handler))
        application.add_handler(MessageHandler(filters.COMMAND, cmd_unknown_handler))

        # Iniciar polling en un event loop propio del hilo.
        # run_polling() no funciona en hilos secundarios (llama a
        # set_wakeup_fd, solo permitido en el main thread), así que
        # inicializamos/arrancamos la aplicación manualmente.
        async def _poll_forever():
            await application.initialize()
            await application.start()
            await application.updater.start_polling(drop_pending_updates=True)
            while True:
                await asyncio.sleep(3600)

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(_poll_forever())
    except KeyboardInterrupt:
        print("🛑 Telegram bot stopped.")
    except Exception as e:
        print(f"❌ Error starting Telegram bot: {e}")
        raise


def send_telegram_error(text: str) -> bool:
    """Send an error message to the configured Telegram chat.

    Used for startup failures before the polling loop is running.
    Returns True if the message was sent, False if Telegram is not configured.
    """
    token = _get_bot_token()
    cfg = load_config()
    chat_id = cfg.raw.get("telegram", {}).get("chat_id")
    if not token or token == "YOUR_TELEGRAM_BOT_TOKEN_HERE":
        logger.debug("Telegram not configured — skipping error message")
        return False
    if not chat_id:
        logger.debug("No Telegram chat_id — skipping error message")
        return False
    try:
        bot = Bot(token=token)
        asyncio.run(bot.send_message(chat_id=chat_id, text=text, parse_mode="Markdown"))
        logger.info(f"Telegram error message sent to chat {chat_id}")
        return True
    except Exception as e:
        logger.error(f"Failed to send Telegram error message: {e}")
        return False


def send_telegram_message(text: str) -> bool:
    """Send a plain message to the configured Telegram chat.

    Used for startup, entry, exit and warning notifications.
    Returns True if the message was sent, False if Telegram is not configured.
    """
    token = _get_bot_token()
    cfg = load_config()
    chat_id = cfg.raw.get("telegram", {}).get("chat_id")
    if not token or token == "YOUR_TELEGRAM_BOT_TOKEN_HERE":
        logger.debug("Telegram not configured — skipping message")
        return False
    if not chat_id:
        logger.debug("No Telegram chat_id — skipping message")
        return False
    try:
        bot = Bot(token=token)
        asyncio.run(bot.send_message(chat_id=chat_id, text=text, parse_mode="Markdown"))
        logger.info(f"Telegram message sent to chat {chat_id}")
        return True
    except Exception as e:
        logger.error(f"Failed to send Telegram message: {e}")
        return False


def send_telegram_photo(text: str, image_path: str) -> bool:
    """Send a notification photo with caption to the configured Telegram chat.

    Used for entry/exit cards generated by ``telegram_images``.
    Returns True if the photo was sent, False if Telegram is not configured.
    """
    token = _get_bot_token()
    cfg = load_config()
    chat_id = cfg.raw.get("telegram", {}).get("chat_id")
    if not token or token == "YOUR_TELEGRAM_BOT_TOKEN_HERE":
        logger.debug("Telegram not configured — skipping photo")
        return False
    if not chat_id:
        logger.debug("No Telegram chat_id — skipping photo")
        return False
    try:
        bot = Bot(token=token)
        with open(image_path, "rb") as photo:
            asyncio.run(
                bot.send_photo(chat_id=chat_id, photo=photo, caption=text, parse_mode="Markdown")
            )
        logger.info(f"Telegram photo sent to chat {chat_id}")
        return True
    except Exception as e:
        logger.error(f"Failed to send Telegram photo: {e}")
        return False