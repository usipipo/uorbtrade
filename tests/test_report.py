import pandas as pd

from orb_bot.report import save_trade_reports


def make_trades():
    return pd.DataFrame([
        {"exit_time_utc": "2025-01-03 14:00:00+00:00", "net_pnl_usdc": 100.0},
        {"exit_time_utc": "2025-01-03 15:00:00+00:00", "net_pnl_usdc": -50.0},
        {"exit_time_utc": "2025-01-10 10:00:00+00:00", "net_pnl_usdc": 200.0},
        {"exit_time_utc": "2025-02-01 09:00:00+00:00", "net_pnl_usdc": -20.0},
    ])


def test_save_trade_reports_writes_all_reports(tmp_path):
    save_trade_reports(make_trades(), str(tmp_path))
    for name in ("daily_report.csv", "weekly_report.csv", "monthly_report.csv"):
        assert (tmp_path / name).exists()


def test_daily_report_aggregation(tmp_path):
    save_trade_reports(make_trades(), str(tmp_path))
    daily = pd.read_csv(tmp_path / "daily_report.csv")
    assert list(daily.columns) == ["period", "trades", "net_pnl_usdc", "win_rate_pct", "wins"]
    row = daily[daily["period"] == "2025-01-03"].iloc[0]
    assert row["trades"] == 2
    assert row["net_pnl_usdc"] == 50.0
    assert row["wins"] == 1
    assert row["win_rate_pct"] == 50.0


def test_weekly_and_monthly_rollups(tmp_path):
    save_trade_reports(make_trades(), str(tmp_path))
    weekly = pd.read_csv(tmp_path / "weekly_report.csv")
    monthly = pd.read_csv(tmp_path / "monthly_report.csv")
    assert len(weekly) == 3
    assert len(monthly) == 2
    jan = monthly[monthly["period"] == "2025-01"].iloc[0]
    assert jan["trades"] == 3
    assert jan["net_pnl_usdc"] == 250.0
