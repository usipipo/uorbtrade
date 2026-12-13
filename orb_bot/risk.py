from __future__ import annotations
import math
from dataclasses import dataclass


@dataclass
class RiskConfig:
    risk_fraction: float = 0.01
    leverage: float = 10.0
    max_leverage: float = 10.0
    reward_risk: float = 1.0
    fee_rate: float = 0.0005
    slippage_bps: float = 2.0
    quantity_step: float = 0.001
    min_quantity: float = 0.001
    max_margin_fraction: float = 0.95


@dataclass
class PositionPlan:
    side: str
    entry: float
    stop: float
    target: float
    quantity: float
    risk_budget: float
    estimated_loss: float
    notional: float
    margin_required: float


def floor_to_step(value: float, step: float) -> float:
    if step <= 0:
        return value
    return math.floor((value + 1e-12) / step) * step


def build_position_plan(
    side: str,
    entry: float,
    orb_high: float,
    orb_low: float,
    equity: float,
    config: RiskConfig | None = None,
) -> PositionPlan | None:
    if config is None:
        config = RiskConfig()
    if side not in ("long", "short"):
        raise ValueError("side must be long or short")
    if equity <= 0 or entry <= 0:
        return None
    if config.leverage <= 0 or config.leverage > config.max_leverage:
        raise ValueError("Requested leverage exceeds configured maximum.")

    stop = orb_low if side == "long" else orb_high
    if side == "long" and stop >= entry:
        return None
    if side == "short" and stop <= entry:
        return None

    unit_price_risk = abs(entry - stop)
    slippage = config.slippage_bps / 10000.0
    # Approximate round-trip trading costs per BTC, including adverse
    # entry/exit slippage and taker fees on both sides.
    cost_per_btc = (
        entry * slippage + stop * slippage
        + entry * config.fee_rate + stop * config.fee_rate
    )
    risk_per_btc = unit_price_risk + cost_per_btc
    risk_budget = equity * config.risk_fraction
    qty_by_risk = risk_budget / risk_per_btc

    max_notional = equity * config.leverage * config.max_margin_fraction
    qty_by_margin = max_notional / entry
    qty = floor_to_step(min(qty_by_risk, qty_by_margin), config.quantity_step)
    if qty < config.min_quantity:
        return None

    target_distance = unit_price_risk * config.reward_risk
    target = entry + target_distance if side == "long" else entry - target_distance
    notional = qty * entry
    margin = notional / config.leverage
    estimated_loss = qty * risk_per_btc

    return PositionPlan(
        side=side, entry=entry, stop=stop, target=target,
        quantity=qty, risk_budget=risk_budget,
        estimated_loss=estimated_loss, notional=notional,
        margin_required=margin,
    )
