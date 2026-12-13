import tempfile
from orb_bot.tracking import SessionTracker, SessionState, TradeRecord


def test_session_tracker_roundtrip():
    with tempfile.TemporaryDirectory() as d:
        path = f"{d}/state.json"
        tracker = SessionTracker(path)
        assert tracker.load() is None

        state = SessionState(session_date="2025-01-06", equity=10000.0)
        trade = TradeRecord(
            session="2025-01-06", side="long", entry=101.0, stop=99.0,
            target=103.0, exit_price=103.0, quantity=1.0, net_pnl=20.0,
            exit_reason="target",
        )
        state = tracker.add_trade(state, trade)

        loaded = tracker.load()
        assert loaded is not None
        assert loaded.session_date == "2025-01-06"
        assert loaded.equity == 10000.0
        assert loaded.trades_today == 1
        assert loaded.trades[0].side == "long"
        assert loaded.trades[0].exit_reason == "target"
