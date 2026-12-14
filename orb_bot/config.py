from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path
import yaml
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

# Load .env file at module import
load_dotenv()


def _load_env_overrides() -> dict:
    """Load UORBTRADE__* environment variables and convert to nested dict.

    Example: UORBTRADE__TELEGRAM__TOKEN=xxx -> {"telegram": {"token": "xxx"}}
    """
    overrides = {}
    prefix = "UORBTRADE__"
    for key, value in os.environ.items():
        if key.startswith(prefix):
            # Remove prefix and split by __
            nested_key = key[len(prefix):].lower()
            parts = nested_key.split("__")
            # Build nested dict
            current = overrides
            for part in parts[:-1]:
                current = current.setdefault(part, {})
            current[parts[-1]] = value
    return overrides


def _merge_dicts(base: dict, override: dict) -> dict:
    """Recursively merge override dict into base dict."""
    result = base.copy()
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _merge_dicts(result[key], value)
        else:
            result[key] = value
    return result


def _load_telegram_token(cfg: dict) -> str | None:
    """Load Telegram bot token from config dict.

    Reads from the 'telegram' section in the config dict.
    """
    telegram = cfg.get("telegram", {})
    token = telegram.get("token")
    return token if token else None


def _load_config_raw(path: str) -> dict:
    """Load raw config from either .yaml or .json file, with env overrides."""
    p = Path(path)
    if p.suffix == ".json":
        with p.open("r", encoding="utf-8") as f:
            base = json.load(f)
    else:
        with p.open("r", encoding="utf-8") as f:
            base = yaml.safe_load(f)

    # Apply environment variable overrides
    env_overrides = _load_env_overrides()
    if env_overrides:
        base = _merge_dicts(base, env_overrides)
        logger.debug(f"Applied env overrides: {list(env_overrides.keys())}")

    return base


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
    def balance(self) -> dict:
        return self.raw.get("balance", {})
    @property
    def backtest(self): return self.raw["backtest"]
    @property
    def runtime(self) -> dict:
        return self.raw["runtime"]
    @property
    def execution(self) -> dict:
        return self.raw.get("execution", {})
    @property
    def mode(self) -> dict:
        return self.raw.get("mode", {})
    @property
    def telegram_token(self) -> str | None:
        return _load_telegram_token(self.raw)


def load_config(path: str = "user_data/config/config.yaml") -> Config:
    raw = _load_config_raw(path)
    cfg = Config(raw)
    validate_config(cfg)
    return cfg


def _get_func_params(func: callable) -> set:
    """Obtener el set de nombres de parámetros de una función (excluyendo self/cls)."""
    import inspect
    try:
        sig = inspect.signature(func)
        return set(sig.parameters.keys())
    except (ValueError, TypeError):
        return set()


def load_strategy(strategy_name: str | None = None, strategy_cfg: dict | None = None) -> tuple:
    """
    Cargar estrategia pluggable dinámicamente.

    Patrón Freqtrade: retorna (función_de_señales, dict_de_params_filtrados).

    Prioridad:
    1. strategy_name y strategy_cfg pasados por argumento (útil para tests)
    2. Config raw cargada desde config.yaml/.json
    3. Fallback a la estrategia por defecto (orb_bot.strategy)

    Returns:
        Tuple[Callable, dict]: (build_signals, params_dict)
        Los params_dict solo contiene keys que la función objetivo acepta.
    """
    # Definir estrategias disponibles con sus params defaults
    strategies = {
        "orb_v1": (
            "user_data.strategies.orb_v1.orb_v1.build_signals",
            {
                "timezone": "America/New_York",
                "range_start": "09:15",
                "range_candles": 3,
                "session_start": "09:30",
                "require_bullish_bearish_body": True,
            },
        ),
        "orb": (
            "orb_bot.strategy.build_orb_signals",
            {
                "timezone": "America/New_York",
                "range_start": "09:15",
                "range_candles": 3,
                "session_start": "09:30",
                "require_bullish_bearish_body": True,
            },
        ),
    }

    # Determinar qué estrategia usar y obtener su función + defaults
    if strategy_name is not None:
        # Usar la estrategia especificada por argumento
        if strategy_name not in strategies:
            raise ValueError(
                f"Estrategia '{strategy_name}' no reconocida. "
                f"Opciones: {list(strategies.keys())}"
            )
        module_path, default_params = strategies[strategy_name]
        selected_name = strategy_name
    elif strategy_cfg is not None and isinstance(strategy_cfg, dict) and strategy_cfg.get("name"):
        # Usar la estrategia indicada en el dict config
        name = strategy_cfg.get("name")
        if name not in strategies:
            raise ValueError(
                f"Estrategia '{name}' no reconocida. "
                f"Opciones: {list(strategies.keys())}"
            )
        module_path, default_params = strategies[name]
        selected_name = name
    else:
        # Fallback: usar la estrategia empaquetada "orb"
        module_path, default_params = strategies["orb"]
        selected_name = "orb"

    # Importar dinámicamente el módulo
    import importlib
    import inspect

    try:
        module = importlib.import_module(module_path.rsplit(".", 1)[0])
        func = getattr(module, module_path.rsplit(".", 1)[1])
    except (ImportError, AttributeError) as e:
        logger.error(f"No se pudo cargar estrategia {module_path}: {e}")
        # Fallback a la estrategia empaquetada
        from orb_bot.strategy import build_orb_signals
        return build_orb_signals, {"timezone": "America/New_York", "range_start": "09:15", "range_candles": 3, "session_start": "09:30", "require_bullish_bearish_body": True}

    # Filtrar default_params para que solo incluyan keys que la función acepte
    func_params = _get_func_params(func)
    filtered_default_params = {k: v for k, v in default_params.items() if k in func_params}

    logger.info(f"Estrategia cargada: {selected_name} desde {module_path} (params filtrados: {list(filtered_default_params.keys())})")
    return func, filtered_default_params


def validate_config(cfg: Config) -> None:
    r = cfg.risk
    s = cfg.strategy
    b = cfg.balance
    ex = cfg.execution
    m = cfg.mode

    # ---- Risk validation (siempre requerido) ----
    if not 0 < float(r["risk_per_trade"]) <= 0.02:
        raise ValueError("risk_per_trade must be > 0 and <= 2% for this baseline.")
    if float(r["leverage"]) <= 0 or float(r["leverage"]) > float(r["max_leverage"]):
        raise ValueError("leverage must be positive and <= max_leverage.")

    # ---- Strategy validation: compatibilidad doble formato ----
    strategy_has_name = "name" in s
    strategy_has_old_keys = "reward_risk" in s

    if strategy_has_name:
        # --- Formato nuevo: {"name": "orb_v1", "params": {...}} ----
        valid_names = ("orb", "orb_v1")
        if s.get("name") not in valid_names:
            raise ValueError(
                f"Nombre de estrategia inválido: {s.get('name')}. "
                f"Opciones: {valid_names}"
            )
        if "params" in s and not isinstance(s["params"], dict):
            raise ValueError("strategy.params debe ser un diccionario")
    elif strategy_has_old_keys:
        # --- Formato antiguo: {"timezone": ..., "reward_risk": ..., ...} ----
        if float(s.get("reward_risk", 0)) <= 0:
            raise ValueError("reward_risk must be positive.")
        if int(s.get("range_candles", 0)) != 3:
            raise ValueError("This ORB implementation expects exactly 3 range candles.")
        if s.get("stop_mode") != "opposite_range_edge":
            raise ValueError("Only opposite_range_edge stop mode is implemented.")
    # Si no tiene ni name ni old keys, usamos defaults (estrategia "orb" empaquetada)

    # ---- Runtime mode ----
    valid_modes = ("paper", "live", "demo")
    if cfg.runtime["mode"] not in valid_modes:
        raise ValueError(f"Mode must be one of: {valid_modes}")

    # ---- Live trading: exige credenciales de exchange ----
    runtime_mode = cfg.runtime.get("mode", "paper")
    trading_mode = m.get("trading_mode", "paper")
    if runtime_mode == "live" and trading_mode == "live":
        ex_cfg = cfg.raw.get("exchange", {})
        exchange_name = ex_cfg.get("name", "hyperliquid")
        if exchange_name == "hyperliquid":
            if not ex_cfg.get("private_key") or not ex_cfg.get("wallet_address"):
                raise ValueError(
                    "Live trading on Hyperliquid requires exchange.private_key and "
                    "exchange.wallet_address (set via .env UORBTRADE__EXCHANGE__PRIVATE_KEY "
                    "and UORBTRADE__EXCHANGE__WALLET_ADDRESS)."
                )
        else:
            has_key = bool(ex_cfg.get("key") or ex_cfg.get("api_key"))
            has_secret = bool(ex_cfg.get("secret"))
            if not (has_key and has_secret):
                raise ValueError(
                    f"Live trading on {exchange_name} requires exchange.key and "
                    "exchange.secret."
                )

    # ---- Market type ----
    valid_market_types = ("futures", "spot")
    if m.get("market_type", "futures") not in valid_market_types:
        raise ValueError(f"Market type must be one of: {valid_market_types}")

    # ---- Order types ----
    valid_order_types = ("limit", "market", "stop", "stop_limit")
    for order_name in ["entry", "exit", "stoploss"]:
        ot = ex.get("order_types", {}).get(order_name, "limit")
        if ot not in valid_order_types:
            raise ValueError(f"Order type '{order_name}' must be one of: {valid_order_types}")

    # ---- Retry settings ----
    retry_wait = ex.get("retry_wait_seconds", 5)
    if not isinstance(retry_wait, int) or retry_wait < 0:
        raise ValueError("retry_wait_seconds must be a non-negative integer")
    max_retries = ex.get("max_retries", 3)
    if not isinstance(max_retries, int) or max_retries < 0:
        raise ValueError("max_retries must be a non-negative integer")

    # ---- Balance ----
    if "initial_equity" not in b:
        raise ValueError("Balance config must contain 'initial_equity'")