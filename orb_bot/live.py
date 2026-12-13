"""
Live execution is deliberately disabled in this first delivery.

Reason: Hyperliquid trigger/stop order parameters, position mode, market
metadata, precision and reduce-only semantics must be verified against the
exact installed CCXT version and the target account before any private-key
order path is enabled. The backtester and public-data downloader are usable.
"""
def refuse_live_trading():
    raise RuntimeError(
        "LIVE TRADING DISABLED. Use backtesting/paper mode first. "
        "A verified Hyperliquid order adapter and exchange-side SL/TP tests "
        "are required before enabling real orders."
    )
