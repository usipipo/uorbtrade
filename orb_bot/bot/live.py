"""
Live execution engine for uorbtrade.

Continuous trading loop driven by config mode:
  - runtime.mode     : "paper" | "live" | "demo"
  - mode.trading_mode: "paper" | "live"
  - runtime.dry_run  : True  -> simulation only, no orders on exchange
                       False -> real orders (only when is_live=True)

Live trading (runtime.mode == "live" and mode.trading_mode == "live" and dry_run == False)
requires exchange.private_key / exchange.wallet_address and sends real orders via CCXT
(Hyperliquid: limit entry; trigger stop/target with reduce_only, grouped normalTpsl).
Paper/demo/dry_run mode simulates entries/exits without touching the exchange.

On each poll cycle, per pair:
  1. fetch recent closed candles
  2. compute ORB signals (find_signals)
  3. if no open trade and a signal exists → build position plan, enter
  4. if an open trade exists → monitor stop / target / session close, exit
"""

from __future__ import annotations

import logging
import os
import tempfile
import time
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Optional

import pandas as pd

from orb_bot.data import normalize_ohlcv
from orb_bot.bot.backtest import find_signals
from orb_bot.bot.pair_state import get_pairs
from orb_bot.risk import RiskConfig, build_position_plan
from orb_bot.store import save_trade
from orb_bot.logging_config import LOGFORMAT, LOG_MAX_BYTES, LOG_BACKUP_COUNT
from orb_bot.bot.telegram_bot import (
    send_telegram_message,
    send_telegram_error,
    send_telegram_photo,
    format_entry_text,
    format_exit_text,
    _wallet_suffix,
)
from orb_bot.bot.telegram_images import make_entry_card, make_exit_card

logger = logging.getLogger(__name__)

# In-memory state: one open trade per pair at most (ORB: 1 trade/session).
# NOTE: not persisted across process restarts (systemd restart clears it);
# see user_data/data/paper_state.json path in runtime.state_path for a
# durable option wired later.  shortcut: in-memory only, upgrade on restart issues.
_open_trades: dict[str, dict] = {}

_LIVE_LOG_CONFIGURED = False

# Designed background artwork for Telegram notification cards
# (project root/public/bg.png).
BACKGROUND_PATH = str(Path(__file__).resolve().parents[2] / "public" / "bg.png")


def setup_live_logging(log_file: str = "user_data/logs/live.log") -> None:
    """Configura un handler de archivo rotativo para el módulo live.

    Patrón freqtrade: RotatingFileHandler (10 MB, 10 copias) + mismo formato
    LOGFORMAT que el logger principal. Los logs también se propagan al logger
    padre (`orb_bot`) para que systemd los capture en stdout/stderr.
    """
    global _LIVE_LOG_CONFIGURED
    if _LIVE_LOG_CONFIGURED:
        return
    _LIVE_LOG_CONFIGURED = True

    Path(log_file).parent.mkdir(parents=True, exist_ok=True)

    handler = RotatingFileHandler(
        log_file, maxBytes=LOG_MAX_BYTES, backupCount=LOG_BACKUP_COUNT, encoding="utf-8"
    )
    handler.setLevel(logging.INFO)
    handler.setFormatter(logging.Formatter(LOGFORMAT))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.info("Live logging initialized → %s", log_file)


def _fetch_recent_candles(exchange, symbol: str, timeframe: str, n_candles: int = 200) -> pd.DataFrame:
    """Fetch the most recent `n_candles` closed candles for `symbol`."""
    rows = exchange.fetch_ohlcv(symbol, timeframe=timeframe, limit=n_candles)
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows, columns=["timestamp", "open", "high", "low", "close", "volume"])
    df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
    return normalize_ohlcv(df)


def _current_price(exchange, symbol: str) -> float:
    """Last traded price for `symbol`."""
    ticker = exchange.fetch_ticker(symbol)
    return float(ticker["last"] or ticker["close"])


def _build_risk_cfg(cfg) -> RiskConfig:
    r = cfg.risk
    s = cfg.strategy
    params = s.get("params", {}) if isinstance(s, dict) else {}
    return RiskConfig(
        risk_fraction=float(r["risk_per_trade"]),
        leverage=float(r["leverage"]),
        max_leverage=float(r["max_leverage"]),
        reward_risk=float(params.get("reward_risk", 1.0)),
        fee_rate=float(r["taker_fee_rate"]),
        slippage_bps=float(r["slippage_bps"]),
        quantity_step=float(r["quantity_step"]),
        min_quantity=float(r["min_quantity"]),
        max_margin_fraction=float(r["max_margin_fraction"]),
    )


def _send_entry_notification(
    pair: str, side: str, entry: float, stop: float, target: float,
    qty: float, dry_run: bool, wallet_address: str,
) -> None:
    """Send entry notification: formatted text + branded image card."""
    label = "SIMULATED" if dry_run else "LIVE"
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    try:
        text = format_entry_text(
            pair=pair, side=side, entry=entry, stop=stop, target=target,
            size_btc=qty, leverage=10.0, wallet_suffix=_wallet_suffix(wallet_address),
            timestamp=timestamp,
        )
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
            img_path = tmp.name
        make_entry_card(
            symbol=pair, side=side, entry=entry, stop=stop, target=target,
            size_btc=qty, wallet_address=wallet_address, output_path=img_path,
            background_path=BACKGROUND_PATH,
        )
        try:
            send_telegram_photo(text, img_path)
        finally:
            try:
                os.remove(img_path)
            except OSError:
                pass
    except Exception as e:
        logger.warning(f"Failed to send entry Telegram notification: {e}")
        # Fallback to plain text so the user still gets notified.
        try:
            send_telegram_message(
                f"📥 *ORB Entry ({label})*\n"
                f"Pair: `{pair}` | Side: `{side.upper()}`\n"
                f"Entry: `{entry:.4f}` | Stop: `{stop:.4f}` | Target: `{target:.4f}`\n"
                f"Qty: `{qty}` BTC | Wallet: `****{_wallet_suffix(wallet_address)}`"
            )
        except Exception as e2:
            logger.warning(f"Fallback entry notification also failed: {e2}")


def _send_exit_notification(
    pair: str, side: str, exit_price: float, exit_reason: str,
    net_pnl: float, dry_run: bool, wallet_address: str,
    entry: float = 0.0, qty: float = 0.0,
) -> None:
    """Send exit notification: formatted text + branded image card."""
    label = "SIMULATED" if dry_run else "LIVE"
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    pnl_pct = ((exit_price - entry) / entry * 100) if entry else 0.0
    direction = 1 if side == "long" else -1
    pnl_pct = pnl_pct * direction
    net = direction * (exit_price - entry) * qty if qty else net_pnl
    try:
        text = format_exit_text(
            pair=pair, side=side, entry=entry, exit_price=exit_price,
            pnl_usdc=net, pnl_pct=pnl_pct, reason=exit_reason,
            size_btc=qty, duration_min=0,
            wallet_suffix=_wallet_suffix(wallet_address), timestamp=timestamp,
        )
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
            img_path = tmp.name
        make_exit_card(
            symbol=pair, side=side, entry=entry, exit_price=exit_price,
            pnl_usdc=net, pnl_pct=pnl_pct, reason=exit_reason,
            size_btc=qty, duration_min=0, wallet_address=wallet_address,
            output_path=img_path,
            background_path=BACKGROUND_PATH,
        )
        try:
            send_telegram_photo(text, img_path)
        finally:
            try:
                os.remove(img_path)
            except OSError:
                pass
    except Exception as e:
        logger.warning(f"Failed to send exit Telegram notification: {e}")
        try:
            send_telegram_message(
                f"📤 *ORB Exit ({label})*\n"
                f"Pair: `{pair}` | Side: `{side.upper()}` | Reason: `{exit_reason}`\n"
                f"Exit: `{exit_price:.4f}` | Net PnL: `{net_pnl:.4f}` USDC\n"
                f"Wallet: `****{_wallet_suffix(wallet_address)}`"
            )
        except Exception as e2:
            logger.warning(f"Fallback exit notification also failed: {e2}")


def _send_error_notification(text: str) -> None:
    try:
        send_telegram_error(text)
    except Exception as e:
        logger.warning(f"Failed to send error Telegram notification: {e}")


def _place_live_entry(exchange, pair: str, side: str, qty: float, entry_px: float,
                      stop: float, target: float) -> Optional[dict]:
    """Send a real Hyperliquid entry order + attached stop/target (reduce_only)."""
    is_buy = side == "long"
    try:
        resp = exchange.bulk_orders(
            [
                {
                    "coin": pair,
                    "is_buy": is_buy,
                    "sz": qty,
                    "limit_px": entry_px,
                    "order_type": {"limit": {"tif": "Gtc"}},
                    "reduce_only": False,
                },
                {
                    "coin": pair,
                    "is_buy": not is_buy,
                    "sz": qty,
                    "limit_px": stop,
                    "order_type": {
                        "trigger": {"triggerPx": stop, "isMarket": True, "tpsl": "sl"}
                    },
                    "reduce_only": True,
                },
                {
                    "coin": pair,
                    "is_buy": not is_buy,
                    "sz": qty,
                    "limit_px": target,
                    "order_type": {
                        "trigger": {"triggerPx": target, "isMarket": True, "tpsl": "tp"}
                    },
                    "reduce_only": True,
                },
            ],
            grouping="normalTpsl",
        )
        status = resp.get("status", "ok") if isinstance(resp, dict) else "ok"
        if status != "ok":
            logger.error(f"{pair}: LIVE entry rejected by exchange: {resp}")
            return None
        logger.info(f"{pair}: LIVE entry sent {side.upper()} {qty} @ ~{entry_px} "
                    f"(stop={stop}, target={target})")
        return resp
    except Exception as e:
        logger.error(f"{pair}: LIVE entry order failed: {e}")
        _send_error_notification(
            f"❌ *LIVE entry failed*\n{pair}: {side.upper()} {qty} @ {entry_px}\n{type(e).__name__}: {e}"
        )
        return None


def _place_live_exit(exchange, pair: str, side: str, qty: float, exit_px: float,
                     exit_reason: str) -> Optional[dict]:
    """Send a real Hyperliquid exit order (reduce_only market close)."""
    is_buy = side == "long"
    # To close: opposite side of the open position, reduce_only.
    try:
        resp = exchange.order(
            pair,
            not is_buy,  # opposite side to close
            qty,
            exit_px,
            {"limit": {"tif": "Ioc"}},
            reduce_only=True,
        )
        status = resp.get("status", "ok") if isinstance(resp, dict) else "ok"
        if status != "ok":
            logger.error(f"{pair}: LIVE exit rejected by exchange: {resp}")
            return None
        logger.info(f"{pair}: LIVE exit sent {side.upper()} close {qty} @ ~{exit_px} "
                    f"({exit_reason})")
        return resp
    except Exception as e:
        logger.error(f"{pair}: LIVE exit order failed: {e}")
        _send_error_notification(
            f"❌ *LIVE exit failed*\n{pair}: {side.upper()} close {qty} @ {exit_px}\n"
            f"{type(e).__name__}: {e}"
        )
        return None


def _enter(
    exchange, pair: str, side: str, entry_price: float, row: pd.Series,
    risk_cfg: RiskConfig, is_live: bool, dry_run: bool, equity: float,
    wallet_address: str = "",
) -> Optional[dict]:
    """Enter a position. Paper/dry_run: simulate. Live: send real Hyperliquid order."""
    entry = float(entry_price)

    plan = build_position_plan(
        side=side, entry=entry,
        orb_high=float(row["orb_high"]), orb_low=float(row["orb_low"]),
        equity=equity, config=risk_cfg,
    )
    if plan is None:
        logger.warning(f"{pair}: position plan rejected (qty below min or invalid stop)")
        return None

    trade = {
        "pair": pair,
        "side": side,
        "entry": entry,
        "stop": plan.stop,
        "target": plan.target,
        "quantity": plan.quantity,
        "entry_time": str(row["timestamp"]),
        "session_date": str(row["local_date"]),
        "is_live": is_live,
        "dry_run": dry_run,
    }

    if is_live and not dry_run:
        resp = _place_live_entry(
            exchange, pair, side, plan.quantity, entry, plan.stop, plan.target
        )
        if resp is None:
            return None  # order rejected; do not open a local trade

    _open_trades[pair] = trade
    _send_entry_notification(
        pair, side, entry, plan.stop, plan.target, plan.quantity, dry_run, wallet_address
    )
    logger.info(
        f"{pair}: {side.upper()} entry @ {entry:.4f} stop={plan.stop:.4f} "
        f"target={plan.target:.4f} qty={plan.quantity} (live={is_live}, dry_run={dry_run})"
    )
    return trade


def _exit(trade: dict, exit_price: float, exit_reason: str, exchange, is_live: bool,
          dry_run: bool, wallet_address: str = "") -> dict:
    """Close a position. Paper/dry_run: record. Live: send real Hyperliquid order."""
    side = trade["side"]
    entry = trade["entry"]
    qty = trade["quantity"]
    direction = 1 if side == "long" else -1

    if is_live and not dry_run:
        _place_live_exit(exchange, trade["pair"], side, qty, exit_price, exit_reason)

    gross = direction * (exit_price - entry) * qty
    net = gross
    record = {
        "pair": trade["pair"],
        "side": side,
        "entry": entry,
        "exit": exit_price,
        "stop": trade["stop"],
        "target": trade["target"],
        "quantity_btc": qty,
        "net_pnl_usdc": net,
        "exit_reason": exit_reason,
        "entry_time": trade["entry_time"],
        "exit_time": str(datetime.now(timezone.utc)),
        "is_live": is_live,
        "dry_run": dry_run,
    }
    try:
        save_trade(record)
    except Exception as e:
        logger.error(f"Failed to persist trade to SQLite: {e}")
    _send_exit_notification(
        trade["pair"], side, exit_price, exit_reason, net, dry_run, wallet_address,
        entry=entry, qty=qty,
    )
    logger.info(
        f"{trade['pair']}: exit {exit_reason} @ {exit_price:.4f} "
        f"net={net:.4f} USDC (live={is_live}, dry_run={dry_run})"
    )
    return record


def _process_pair(exchange, pair: str, timeframe: str, strategy_cfg: dict,
                  risk_cfg: RiskConfig, is_live: bool, dry_run: bool, equity: float,
                  wallet_address: str = "") -> None:
    """One poll cycle for a single pair."""
    df = _fetch_recent_candles(exchange, pair, timeframe)
    if df.empty or len(df) < 10:
        return

    signals = find_signals(df, strategy_cfg)
    last = signals.iloc[-1]

    # --- No open trade: look for an entry signal on the last closed candle ---
    if pair not in _open_trades:
        side = "long" if bool(last["long_signal"]) else "short" if bool(last["short_signal"]) else None
        if side is None:
            return
        # Enter at the current price (the next candle's open hasn't formed yet).
        entry_price = _current_price(exchange, pair)
        _enter(exchange, pair, side, entry_price, last, risk_cfg,
               is_live, dry_run, equity, wallet_address)
        return

    # --- Open trade: monitor stop / target ---
    trade = _open_trades[pair]
    price = _current_price(exchange, pair)
    direction = 1 if trade["side"] == "long" else -1

    exit_reason = None
    exit_price = None
    if direction * (price - trade["stop"]) <= 0:
        exit_reason, exit_price = "stop", trade["stop"]
    elif direction * (price - trade["target"]) >= 0:
        exit_reason, exit_price = "target", trade["target"]

    if exit_reason is not None:
        _exit(trade, exit_price, exit_reason, exchange, is_live, dry_run, wallet_address)
        del _open_trades[pair]


def run_live(exchange, pairs: list[str], cfg, is_live: bool = False,
             dry_run: bool = True) -> None:
    """Continuous trading loop. Runs forever until interrupted (Ctrl+C / SIGTERM).

    Args:
        exchange: CCXT exchange instance (validated connection).
        pairs: list of symbols to trade.
        cfg: Config object.
        is_live: True when runtime.mode==live and mode.trading_mode==live.
        dry_run: True -> simulate only, no orders on exchange.
    """
    poll_seconds = int(cfg.runtime.get("poll_seconds", 10))
    timeframe = cfg.exchange.get("timeframe", "5m")

    # Normalize strategy config (supports both new {"name":..., "params":...} and old flat)
    s_raw = cfg.strategy
    if isinstance(s_raw, dict) and s_raw.get("name") and "params" in s_raw:
        strategy_cfg = s_raw["params"]
    else:
        strategy_cfg = s_raw

    risk_cfg = _build_risk_cfg(cfg)
    equity = float(cfg.balance.get("initial_equity", 10000.0))

    setup_live_logging()

    logger.info(
        f"Live loop started (mode={'live' if is_live else 'paper/demo'}, "
        f"dry_run={dry_run}, pairs={pairs}, timeframe={timeframe}, poll={poll_seconds}s)"
    )

    while True:
        pairs = get_pairs()
        for pair in pairs:
            try:
                _process_pair(exchange, pair, timeframe, strategy_cfg, risk_cfg,
                              is_live, dry_run, equity,
                              wallet_address=str(cfg.exchange.get("wallet_address", "")))
            except Exception as e:
                logger.error(f"Error processing {pair}: {e}")
                _send_error_notification(
                    f"⚠️ *Error processing {pair}*\n{type(e).__name__}: {e}"
                )
        time.sleep(poll_seconds)
