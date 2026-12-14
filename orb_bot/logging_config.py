from __future__ import annotations

import logging
import logging.config
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any


# Log format identical to freqtrade's LOGFORMAT for consistency.
LOGFORMAT = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"

# Default rotating file handler settings (mirrors freqtrade).
LOG_MAX_BYTES = 10 * 1024 * 1024  # 10 MB
LOG_BACKUP_COUNT = 10

# Third-party logger levels (freqtrade pattern: quiet noisy libs by default).
THIRD_PARTY_LOGGERS: dict[str, int] = {
    "ccxt.base.exchange": logging.WARNING,
    "ccxt": logging.WARNING,
    "telegram": logging.WARNING,
    "requests": logging.WARNING,
    "urllib3": logging.WARNING,
    "asyncio": logging.WARNING,
    "httpx": logging.WARNING,
}


def _file_handler(log_file: str) -> RotatingFileHandler:
    """Build a RotatingFileHandler for `log_file` (freqtrade pattern)."""
    log_path = Path(log_file)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        log_file, maxBytes=LOG_MAX_BYTES, backupCount=LOG_BACKUP_COUNT, encoding="utf-8"
    )
    handler.setFormatter(logging.Formatter(LOGFORMAT))
    return handler


def setup_project_logger(
    name: str = "orb_bot",
    log_file: str | None = None,
    level: int = logging.INFO,
    verbosity: int = 1,
) -> logging.Logger:
    """
    Configura el logger principal del proyecto ORB.

    Patrón freqtrade:
      - StreamHandler a stderr (capturado por systemd/journal)
      - RotatingFileHandler opcional (rotación 10 MB, 10 copias)
      - Formato igual a freqtrade (asctime - name - levelname - message)
      - Niveles de terceros silenciados por defecto

    Args:
        name: Nombre del logger.
        log_file: Ruta opcional a archivo de log con rotación. None → solo stderr.
        level: Nivel de este logger.
        verbosity: 0 = solo errores, 1 = INFO (defecto), >=2 = DEBUG.

    Returns:
        Logger configurado.
    """
    logger = logging.getLogger(name)
    logger.setLevel(level if verbosity >= 1 else logging.WARNING)

    # Evitar handlers duplicados si ya está configurado.
    if logger.handlers:
        return logger

    formatter = logging.Formatter(LOGFORMAT)

    # Handler de consola (stderr) — igual que freqtrade setup_logging_pre.
    stderr_handler = logging.StreamHandler()
    stderr_handler.setLevel(logging.DEBUG if verbosity >= 2 else level)
    stderr_handler.setFormatter(formatter)
    logger.addHandler(stderr_handler)

    # Handler de archivo rotativo (patrón freqtrade RotatingFileHandler).
    if log_file:
        logger.addHandler(_file_handler(log_file))

    # Silenciar librerías de terceros ruidosas (patrón freqtrade _set_log_levels).
    for lib_name, lib_level in THIRD_PARTY_LOGGERS.items():
        logging.getLogger(lib_name).setLevel(lib_level)

    logger.info("Logger configurado - nivel: %s", logging.getLevelName(level))
    if log_file:
        logger.info("Output de log: consola + archivo rotativo %s", log_file)
    else:
        logger.info("Output de log: solo consola")

    return logger


def setup_logging_dict(
    log_file: str | None = None, verbosity: int = 1
) -> dict[str, Any]:
    """
    Devuelve un dict de configuración al estilo freqtrade `FT_LOGGING_CONFIG`,
    listo para pasar a `logging.config.dictConfig`.

    Útil si se prefiere dictConfig sobre el logger directo.
    """
    config: dict[str, Any] = {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "standard": {"format": LOGFORMAT},
        },
        "handlers": {
            "console": {
                "class": "logging.StreamHandler",
                "formatter": "standard",
                "stream": "ext://sys.stderr",
            },
        },
        "root": {
            "handlers": ["console"],
            "level": "DEBUG" if verbosity >= 2 else "INFO",
        },
    }

    if log_file:
        config["handlers"]["file"] = {
            "class": "logging.handlers.RotatingFileHandler",
            "formatter": "standard",
            "filename": log_file,
            "maxBytes": LOG_MAX_BYTES,
            "backupCount": LOG_BACKUP_COUNT,
            "encoding": "utf-8",
        }
        config["root"]["handlers"].append("file")

    for lib_name, lib_level in THIRD_PARTY_LOGGERS.items():
        config.setdefault("loggers", {})[lib_name] = {
            "level": logging.getLevelName(lib_level),
            "propagate": True,
        }

    return config
