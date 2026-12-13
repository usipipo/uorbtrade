from orb_bot.risk import RiskConfig, build_position_plan


def test_risk_and_leverage_cap():
    cfg = RiskConfig(
        risk_fraction=0.01, leverage=10, max_leverage=10, reward_risk=1,
        fee_rate=0.0005, slippage_bps=2, quantity_step=0.001,
        min_quantity=0.001, max_margin_fraction=0.95,
    )
    p = build_position_plan(
        side="long", entry=101, orb_high=100.8, orb_low=99,
        equity=10000, config=cfg,
    )
    assert p is not None
    assert p.stop == 99
    assert p.target == 103
    assert p.margin_required <= 10000 * 0.95


def test_reject_wrong_side_stop():
    p = build_position_plan(
        side="long", entry=98, orb_high=100, orb_low=99,
        equity=10000,
    )
    assert p is None
