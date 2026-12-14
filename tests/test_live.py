"""Self-checks for the live execution loop (dry-run + simulated live orders)."""

from types import SimpleNamespace

import pandas as pd

from orb_bot.bot import live
from orb_bot.risk import RiskConfig

OHLCV = ["timestamp", "open", "high", "low", "close", "volume"]

SIGNALS = pd.DataFrame({
    "timestamp": pd.date_range("2025-01-06 14:15:00+00:00", periods=4, freq="5min"),
    "open": [100.0, 100.2, 100.1, 101.2],
    "high": [100.5, 100.6, 100.7, 101.5],
    "low": [99.8, 99.9, 99.7, 100.8],
    "close": [100.2, 100.1, 100.3, 101.2],
    "volume": [1.0, 1.0, 1.0, 1.0],
    "orb_high": [None, None, None, 100.7],
    "orb_low": [None, None, None, 99.7],
    "long_signal": [False, False, False, True],
    "short_signal": [False, False, False, False],
    "local_date": ["2025-01-06"] * 4,
})

NO_SIGNAL = SIGNALS.copy()
NO_SIGNAL.loc[3, "long_signal"] = False


def _cfg():
    return SimpleNamespace(
        runtime={"poll_seconds": 1},
        exchange={"timeframe": "5m"},
        balance={"initial_equity": 10000.0},
        risk={
            "risk_per_trade": 0.01, "leverage": 10.0, "max_leverage": 10.0,
            "taker_fee_rate": 0.0005, "slippage_bps": 2.0,
            "quantity_step": 0.001, "min_quantity": 0.001,
            "max_margin_fraction": 0.95,
        },
        strategy={"name": "orb", "params": {"reward_risk": 1.0}},
    )


def _risk():
    return RiskConfig(
        risk_fraction=0.01, leverage=10.0, max_leverage=10.0,
        reward_risk=1.0, fee_rate=0.0005, slippage_bps=2.0,
        quantity_step=0.001, min_quantity=0.001, max_margin_fraction=0.95,
    )


class FakeExchange:
    def __init__(self, ticker_price: float):
        self.price = ticker_price
        self.orders = []  # (method, kwargs)

    def fetch_ohlcv(self, symbol, timeframe, limit):
        # Generate 50 distinct candles so normalize_ohlcv keeps >= 10 rows
        # (drop_duplicates on timestamp would collapse repeated values).
        base_ts = pd.Timestamp("2025-01-06 14:15:00+00:00")
        rows = []
        o, h, l, c, v = 100.0, 100.5, 99.8, 100.2, 1.0
        for i in range(50):
            ts = base_ts + pd.Timedelta(minutes=5 * i)
            rows.append([ts.value // 1_000_000, o + i * 0.01, h + i * 0.01,
                         l + i * 0.01, c + i * 0.01, v])
        return rows[:limit]

    def fetch_ticker(self, symbol):
        return {"last": self.price, "close": self.price}

    def order(self, symbol, is_buy, amount, price, params=None, **kwargs):
        self.orders.append((
            "order",
            dict(symbol=symbol, is_buy=is_buy, amount=amount, price=price,
                 params=params, reduce_only=kwargs.get("reduce_only")),
        ))
        return {"status": "ok"}

    def bulk_orders(self, orders, grouping=None):
        self.orders.append(("bulk", dict(orders=orders, grouping=grouping)))
        return {"status": "ok"}


def _capture_trades(monkeypatch):
    captured = []
    monkeypatch.setattr(live, "save_trade", lambda trade: captured.append(trade))
    return captured


def test_entry_without_signal_opens_nothing(monkeypatch):
    monkeypatch.setattr(live, "find_signals", lambda df, cfg: NO_SIGNAL)
    captured = _capture_trades(monkeypatch)
    ex = FakeExchange(101.2)
    live._open_trades.clear()
    live._process_pair(ex, "BTC/USDC:USDC", "5m", _cfg().strategy, _risk(),
                       False, True, 10000.0)
    assert live._open_trades == {}
    assert captured == []
    assert ex.orders == []


def test_dry_run_entry_then_stop_exit(monkeypatch):
    monkeypatch.setattr(live, "find_signals", lambda df, cfg: SIGNALS)
    captured = _capture_trades(monkeypatch)
    ex = FakeExchange(101.2)
    live._open_trades.clear()
    live._process_pair(ex, "BTC/USDC:USDC", "5m", _cfg().strategy, _risk(),
                       False, True, 10000.0)

    assert "BTC/USDC:USDC" in live._open_trades
    trade = live._open_trades["BTC/USDC:USDC"]
    assert trade["side"] == "long"
    assert trade["entry"] == 101.2
    assert ex.orders == []  # dry run: no orders reach the exchange
    assert captured == []  # nothing closed yet

    # price crosses the stop -> exit
    ex.price = trade["stop"] - 0.5
    live._process_pair(ex, "BTC/USDC:USDC", "5m", _cfg().strategy, _risk(),
                       False, True, 10000.0)

    assert "BTC/USDC:USDC" not in live._open_trades
    assert len(captured) == 1
    record = captured[0]
    assert record["exit_reason"] == "stop"
    assert record["exit"] == trade["stop"]
    assert record["net_pnl_usdc"] == (trade["stop"] - trade["entry"]) * trade["quantity"]
    assert record["dry_run"] is True


def test_live_mode_sends_entry_and_exit_orders(monkeypatch):
    monkeypatch.setattr(live, "find_signals", lambda df, cfg: SIGNALS)
    captured = _capture_trades(monkeypatch)
    ex = FakeExchange(101.2)
    live._open_trades.clear()
    live._process_pair(ex, "BTC/USDC:USDC", "5m", _cfg().strategy, _risk(),
                       True, False, 10000.0)

    assert len(ex.orders) == 1
    method, args = ex.orders[0]
    assert method == "bulk" and args["grouping"] == "normalTpsl"
    legs = args["orders"]
    assert len(legs) == 3
    assert legs[0]["reduce_only"] is False
    assert legs[0]["order_type"] == {"limit": {"tif": "Gtc"}}
    assert all(l["reduce_only"] is True for l in legs[1:])
    assert {l["order_type"]["trigger"]["tpsl"] for l in legs[1:]} == {"sl", "tp"}

    trade = live._open_trades["BTC/USDC:USDC"]
    ex.price = trade["stop"] - 0.5
    live._process_pair(ex, "BTC/USDC:USDC", "5m", _cfg().strategy, _risk(),
                       True, False, 10000.0)

    assert "BTC/USDC:USDC" not in live._open_trades
    assert any(m == "order" and kw["reduce_only"] is True for m, kw in ex.orders)
    assert captured and captured[0]["exit_reason"] == "stop"
    assert captured[0]["dry_run"] is False
