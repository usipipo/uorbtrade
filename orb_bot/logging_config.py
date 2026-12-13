from __future__ import annotations

import logging
import sys
from pathlib import Path

def setup_project_logger(
    name: str = "orb_bot",
    log_file: str | None = None,
    level: int = logging.INFO,
) -> logging.Logger:
    """
    Configura el logger principal del proyecto ORB.

    Args:
        name: Nombre del logger (usualmente el nombre del módulo o del proyecto)
        log_file: Ruta opcional a un archivo de log. Si es None, solo output a stderr.
        level: Nivel de logging (DEBUG, INFO, WARNING, ERROR, CRITICAL)

    Returns:
        Logger configurado listo para usar
    """
    logger = logging.getLogger(name)
    logger.setLevel(level)

    # Evitar añadir handlers duplicados si el logger ya está configurado
    if logger.handlers:
        return logger

    # Formato: marca de tiempo | nivel | módulo:línea | mensaje
    format_str = "%(asctime)s | %(levelname)-8s | %(name)s:%(lineno)d | %(message)s"
    formatter = logging.Formatter(format_str, datefmt="%Y-%m-%d %H:%M:%S")

    # Handler para stderr (consola)
    stderr_handler = logging.StreamHandler(sys.stderr)
    stderr_handler.setLevel(level)
    stderr_handler.setFormatter(formatter)
    logger.addHandler(stderr_handler)

    # Handler opcional para archivo de log
    if log_file:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_path, encoding="utf-8")
        file_handler.setLevel(level)
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

    # Log de confirmación inicial
    logger.info(f"Logger configurado - nivel: {logging.getLevelName(level)}")
    if log_file:
        logger.info(f"Output de log: consola + archivo {log_file}")
    else:
        logger.info("Output de log: solo consola")

    return logger


# Logger por defecto del proyecto (configurado al importar)
default_logger = setup_project_logger(
    name="orb_bot",
    log_file="user_data/logs/orb_bot.log",
    level=logging.INFO,
)

# Niveles de ayuda
LOG_LEVELS = {
    "DEBUG": logging.DEBUG,
    "INFO": logging.INFO,
    "WARNING": logging.WARNING,
    "ERROR": logging.ERROR,
    "CRITICAL": logging.CRITICAL,
}

# Mensajes de log predefinidos para consistencia
class Messages:
    """Mensajes de log estandarizados para consistencia en el proyecto."""

    # Estrategia
    STRATEGY_LOAD = "Estrategia {name} cargada desde {source} (params: {params})"
    STRATEGY_SIGNALS = "Señales generadas: {long_count} long, {short_count} short"
    STRATEGY_PARAMS_FILTERED = "Params filtrados a {filter_count} keys aceptadas por la función"

    # Backtest
    BACKTEST_START = "Iniciando backtest: {initial_equity} USDC initial equity"
    BACKTEST_COMPLETE = "Backtest completado: {final_equity} USDC final equity "
    BACKTEST_TRADES = "({total_trades} trades, {win_rate:.1f}% win rate)"

    # Telegram
    TELEGRAM_START = "Iniciando bot de Telegram"
    TELEGRAM_STOP = "Bot de Telegram detenido"
    TELEGRAM_MESSAGE = "Mensaje recibido de Telegram: {command}"

    # Errores
    ERROR_UNEXPECTED = "Error inesperado en {component}: {error}"
    VALIDATION_ERROR = "Error de validación en {component}: {error}"