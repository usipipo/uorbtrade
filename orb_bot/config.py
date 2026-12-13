from dataclasses import dataclass
from pathlib import Path
import yaml


@dataclass(frozen=True)
class Config:
    raw: dict

    @property
    def exchange(self): return self.raw["exchange"]
    @property
    def strategy(self): return self.raw["strategy"]
    @property
    def risk(self): return self.raw["risk"]
    @property
    def backtest(self): return self.raw["backtest"]
    @property
    def runtime(self): return self.raw["runtime"]


def load_config(path: str = "user_data/config/config.yaml") -> Config:
    with Path(path).open("r", encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    cfg = Config(raw)
    validate_config(cfg)
    return cfg


def validate_config(cfg: Config) -> None:
    r = cfg.risk
    s = cfg.strategy
    if not 0 < float(r["risk_per_trade"]) <= 0.02:
        raise ValueError("risk_per_trade must be > 0 and <= 2% for this baseline.")
    if float(r["leverage"]) <= 0 or float(r["leverage"]) > float(r["max_leverage"]):
        raise ValueError("leverage must be positive and <= max_leverage.")
    if float(s["reward_risk"]) <= 0:
        raise ValueError("reward_risk must be positive.")
    if int(s["range_candles"]) != 3:
        raise ValueError("This ORB implementation expects exactly 3 range candles.")
    if s["stop_mode"] != "opposite_range_edge":
        raise ValueError("Only opposite_range_edge stop mode is implemented.")
    if cfg.runtime["mode"] not in ("paper", "backtest"):
        raise ValueError("Only paper/backtest modes are enabled. Live order execution is intentionally disabled.")
