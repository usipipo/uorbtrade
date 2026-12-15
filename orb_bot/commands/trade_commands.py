"""
Trade command - continuous trading loop (paper or live).

Mirrors freqtrade's `trade` subcommand: validates the exchange connection,
starts Telegram if enabled, loads the pairlist (static or volume-based,
freqtrade-compatible), then runs the live loop forever.

Safety:
  - runtime.mode == "live" AND mode.trading_mode == "live"  -> live orders
  - runtime.dry_run == True                                 -> simulation only,
                                                                no orders on exchange
  - default: paper + dry_run (no real orders, no risk)
"""

import logging
from typing import Any

from orb_bot.config import load_config
from orb_bot.data import validate_exchange_connection
from orb_bot.init import initialize_bot
from orb_bot.wallets import set_exchange
from orb_bot.pairlist import load_pairlist
from orb_bot.bot.live import run_live
from orb_bot.bot.telegram_bot import send_telegram_error, send_telegram_message

logger = logging.getLogger(__name__)


def start_trade(args: dict[str, Any]) -> None:
    """Continuous trading loop (paper or live), driven by config mode."""
    config_path = args.get("config", "user_data/config/config.yaml")
    if isinstance(config_path, list):
        config_path = config_path[0]

    cfg = load_config(config_path)

    # ---- 1. Modo de operación desde config.yaml ----
    runtime_mode = str(cfg.runtime.get("mode", "paper"))      # paper | live | demo
    trading_mode = str(cfg.mode.get("trading_mode", "paper"))  # paper | live
    # CLI --dry-run fuerza simulación (seguridad): no puede desactivar dry_run.
    dry_run = bool(cfg.runtime.get("dry_run", True)) or bool(args.get("dry_run", False))

    is_live = runtime_mode == "live" and trading_mode == "live"
    is_demo = runtime_mode in ("demo", "paper") or trading_mode in ("demo", "paper")

    mode_label = "LIVE" if is_live else ("DRY-RUN" if dry_run else "PAPER")
    logger.info(f"Trading mode: {mode_label} (dry_run={dry_run})")

    # ---- 2. Si live, exigir credenciales de exchange (fallo -> parar + Telegram) ----
    if is_live and not dry_run:
        ex = cfg.exchange
        exchange_name = str(ex.get("name", "hyperliquid"))
        if exchange_name == "hyperliquid":
            if not ex.get("private_key") or not ex.get("wallet_address"):
                msg = (
                    "❌ *Live trading blocked at startup*\n"
                    "Mode is `live` but Hyperliquid credentials are missing.\n"
                    "Set `exchange.private_key` and `exchange.wallet_address` in `.env` "
                    "(UORBTRADE__EXCHANGE__PRIVATE_KEY / WALLET_ADDRESS) or switch "
                    "`runtime.mode` to `paper` / `demo` or set `runtime.dry_run: true`."
                )
                send_telegram_error(msg)
                raise RuntimeError(msg.replace("*", ""))
        else:
            if not ex.get("key") or not ex.get("secret"):
                msg = (
                    "❌ *Live trading blocked at startup*\n"
                    f"Mode is `live` but `{exchange_name}` credentials are missing.\n"
                    "Set `exchange.key` / `exchange.secret` in `.env` or switch "
                    "`runtime.mode` to `paper` / `demo` or set `runtime.dry_run: true`."
                )
                send_telegram_error(msg)
                raise RuntimeError(msg.replace("*", ""))

    # ---- 3. Validar conexión con la exchange (fallo -> parar + Telegram) ----
    try:
        exchange = validate_exchange_connection(cfg.raw)
        logger.info(f"Exchange '{exchange.name}' connection validated")
    except Exception as e:
        msg = f"❌ *Startup failed — exchange connection*\n{type(e).__name__}: {e}"
        send_telegram_error(msg)
        raise

    # Register the exchange instance so /balance can query real wallet balances.
    set_exchange(exchange)

    # ---- 4. Inicializar bot (arranca Telegram en segundo plano si enabled) ----
    try:
        initialize_bot(cfg)
    except Exception as e:
        msg = f"❌ *Startup failed — bot initialization*\n{type(e).__name__}: {e}"
        send_telegram_error(msg)
        raise

    # ---- 5. Cargar pairlist (estática o por volumen, estilo freqtrade) ----
    try:
        pairlist = load_pairlist(cfg.raw, exchange)
        pairs = pairlist.gen_pairlist()
        if not pairs:
            msg = "❌ *Startup failed — no pairs*\nPairlist returned no pairs. Check exchange.pair_whitelist / pairlists in config."
            send_telegram_error(msg)
            raise RuntimeError(msg)
        logger.info(f"Using pairs ({pairlist.name}): {pairs}")
    except Exception as e:
        msg = f"❌ *Startup failed — pairlist*\n{type(e).__name__}: {e}"
        send_telegram_error(msg)
        raise

    # ---- 6. Safety check: verificar que cada par es operable (fetch_ticker) ----
    for pair in pairs:
        try:
            ticker = exchange.fetch_ticker(pair)
            last = float(ticker.get("last") or ticker.get("close") or 0)
            if last <= 0:
                raise ValueError(f"Invalid ticker price for {pair}: {last}")
            logger.info(f"Safety check OK: {pair} last={last}")
        except Exception as e:
            msg = f"❌ *Safety check failed — pair not operable*\n{pair}: {type(e).__name__}: {e}"
            send_telegram_error(msg)
            raise

    # ---- 7. Notificación de arranque a Telegram ----
    try:
        send_telegram_message(
            "🟢 *ORB Bot started*\n"
            f"Mode: `{mode_label}` | Exchange: `{exchange.name}`\n"
            f"Pairs: `{', '.join(pairs)}` | Timeframe: `{cfg.exchange.get('timeframe', '5m')}`\n"
            f"Poll: `{int(cfg.runtime.get('poll_seconds', 10))}s`"
        )
    except Exception as e:
        logger.warning(f"Failed to send startup Telegram message: {e}")

    # ---- 8. Bucle continuo de trading (no regresa hasta señal/interrupción) ----
    run_live(exchange, pairs, cfg, is_live=is_live, dry_run=dry_run)
