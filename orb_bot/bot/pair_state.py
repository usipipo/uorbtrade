"""
Pair state — pares tradables en memoria, persistidos en config.yaml.

Lee y escribe ``exchange.pair_whitelist`` del config para que comandos
como /addpair y /removepair surtan efecto sin reiniciar el bot.

Llamado por:
- orb_bot/bot/telegram_bot.py (handlers /addpair, /removepair)
- orb_bot/bot/live.py (refresca la lista de pairs en cada ciclo)

No existe ningún archivo equivalente: pairlist.py solo lee el whitelist
estático en el arranque y no expone add/remove/persist.

Esquema: lee/escribe ``exchange.pair_whitelist`` (lista de strings
"BASE/QUOTE:SETTLE") en user_data/config/config.yaml vía PyYAML.

Instrucción del usuario: replicar pares de ftrade config y agregar
comandos Telegram /addpair y /removepair para gestionar pares dinámicamente.
"""

from __future__ import annotations

from pathlib import Path
import re
from typing import Optional

from orb_bot.config import load_config

_PAIR_RE = re.compile(r"^[A-Z0-9:/.-]+$")


def _config_path() -> Path:
    return Path("user_data/config/config.yaml")


def get_pairs() -> list[str]:
    """Devuelve la lista actual de pares tradables desde config.yaml."""
    cfg = load_config()
    whitelist = cfg.exchange.get("pair_whitelist") or []
    return [p for p in whitelist if p]


def add_pair(pair: str) -> tuple[bool, str]:
    """Agrega un par a pair_whitelist si no existe. Devuelve (ok, mensaje)."""
    pair = pair.strip().upper()
    if not _PAIR_RE.match(pair):
        return False, f"Par inválido: `{pair}`. Formato esperado: BASE/QUOTE:SETTLE"

    pairs = get_pairs()
    if pair in pairs:
        return False, f"Ya existe: `{pair}`"

    pairs.append(pair)
    _save_pairs(pairs)
    return True, f"Agregado: `{pair}`"


def remove_pair(pair: str) -> tuple[bool, str]:
    """Quita un par de pair_whitelist si existe. Devuelve (ok, mensaje)."""
    pair = pair.strip().upper()
    pairs = get_pairs()
    if pair not in pairs:
        return False, f"No existe: `{pair}`"

    pairs.remove(pair)
    _save_pairs(pairs)
    return True, f"Eliminado: `{pair}`"


def _save_pairs(pairs: list[str]) -> None:
    """Persiste pair_whitelist en config.yaml preservando el resto.

    Lee/escribe el archivo YAML directamente (sin load_config) para no
    inyectar valores de .env (claves privadas, token de Telegram) en el
    archivo de config, que nunca debe contener credenciales en texto claro.
    """
    import yaml

    path = _config_path()
    with path.open("r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    cfg.setdefault("exchange", {})["pair_whitelist"] = pairs
    with path.open("w", encoding="utf-8") as f:
        yaml.dump(cfg, f, default_flow_style=False, sort_keys=False)
