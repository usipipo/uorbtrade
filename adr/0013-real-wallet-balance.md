# ADR-0013: Real wallet balance via CCXT for /balance Telegram command

**Date**: 2026-12-14
**Status**: accepted
**Deciders**: user, Claude Code

**Supersedes:** `_cmd_balance()` in `orb_bot/bot/telegram_bot.py` that only read
`backtest.initial_equity` from config.yaml (a static 10,000 USDC value), never
consulting the actual exchange wallet.
**Linked from:** `orb_bot/wallets.py` (new module), `orb_bot/commands/trade_commands.py`
(registers exchange instance), `orb_bot/bot/telegram_bot.py` (`_cmd_balance` now
calls `get_balance("USDC")`).
**User instruction:** "vamos a lo real" — connect /balance to the real wallet
balance in Hyperliquid via CCXT.

## Context

The `/balance` Telegram command displayed only `initial_equity` from
`config.yaml` (10,000 USDC static), which does not reflect the actual funds in
the Hyperliquid wallet. freqtrade solves this with a dedicated `Wallets` class
(`freqtrade/wallets.py`) that wraps the CCXT exchange instance and exposes
`get_free()`/`get_total()`/`get_all_balances()`, refreshing from
`exchange.fetch_balance()` in live mode and from the DB in dry-run mode.

## Decision

- Create `orb_bot/wallets.py` with:
  - `set_exchange(exchange)` — stores the CCXT exchange instance in a module
    global.
  - `get_balance(currency="USDC")` — calls `exchange.fetch_balance()` and
    returns `{free, used, total}`, or `None` if the exchange is not set or the
    query fails.
- In `trade_commands.py`, after `validate_exchange_connection()`, call
  `set_exchange(exchange)` so the live trading loop's exchange instance is
  registered for balance queries.
- In `telegram_bot.py`, `_cmd_balance()` first tries `get_balance("USDC")`.
  If a real balance is available and `dry_run` is False, it shows free/used/total
  plus PnL vs initial equity. Otherwise it falls back to the simulated config
  value (paper / dry-run / missing credentials).

## Alternatives Considered

### Alternative 1: Create a new CCXT exchange instance inside /balance
- **Pros**: No need to thread the exchange instance through modules.
- **Cons**: Would require re-reading credentials and re-authenticating on every
  /balance call; wasteful and could hit rate limits.
- **Why not**: Reusing the already-authenticated exchange instance from the
  trading loop is cheaper and consistent with freqtrade's `Wallets` pattern.

### Alternative 2: Store balance in SQLite and read from there
- **Pros**: No exchange API call needed.
- **Cons**: Balance would be stale (only updated on trades), not real-time.
- **Why not**: The user explicitly wants real wallet balance ("vamos a lo real").

### Alternative 3: Always query exchange, even in dry-run/paper
- **Pros**: Simple code path.
- **Cons**: In paper/dry-run mode, credentials may not be configured
  (`key=''`, `secret=''`), so `fetch_balance()` would fail with auth errors.
- **Why not**: Fall back to simulated config balance when dry_run is True or
  credentials are missing.

## Consequences

### Positive
- `/balance` shows real USDC wallet balance from Hyperliquid when live trading
  with credentials.
- Graceful fallback to simulated balance in paper/dry-run mode.
- Follows freqtrade's `Wallets` pattern (exchange-wrapped balance layer).

### Negative
- Requires `exchange.private_key` and `exchange.wallet_address` (via
  `UORBTRADE__EXCHANGE__*` env vars) for live balance queries; otherwise
  falls back silently to simulated balance.
- The exchange instance registered via `set_exchange()` is the one created in
  `trade_commands.py`; `initialize_bot()` in `init.py` creates a separate
  instance for its own validation (minor redundancy, no functional impact).

### Risks
- `fetch_balance()` on Hyperliquid requires proper authentication; misconfigured
  credentials will cause `/balance` to fall back to simulated balance without
  error to the user (logged as warning).
- Module-global `_exchange` is not thread-safe, but only written once at startup
  and read afterwards, so this is acceptable.
