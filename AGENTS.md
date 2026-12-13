# AGENTS

Este proyecto es un bot de trading ORB (Opening Range Breakout) independiente de Freqtrade, para BTC/USDC perpetual en Hyperliquid, velas 5m, hora de Nueva York.

## Estructura

- `orb_bot/` — código del bot
  - `strategy.py` — `build_orb_signals()`: ORH/ORL de 3 velas NY 09:15-09:30, ruptura por cierre, 1 señal/sesión
  - `risk.py` — `build_position_plan()`: qty por 1% equity, stop en borde opuesto, TP 1:1
  - `data.py` — OHLCV normalizado, carga CSV, descarga CCXT (Hyperliquid solo)
  - `backtest.py` — `run_backtest()`: entrada en open de vela siguiente, salida SL/TP/cierre de sesión
  - `cli.py` — `download` y `backtest`
  - `paper.py` — plan de papel sobre vela cerrada (sin órdenes)
  - `live.py` — ejecución en vivo DESHABILITADA (lanza RuntimeError)
  - `tracking.py` — `SessionTracker`: persiste estado de sesión (JSON) para agentes
- `tests/` — pytest: test_strategy.py, test_risk.py, test_tracking.py
- `adr/` — Architecture Decision Records (0001-0009, todos accepted)
- `user_data/config/config.yaml` — exchange, strategy, risk, backtest, runtime
- `user_data/data/` — datos OHLCV (CSV descargados)
- `user_data/backtest_results/` — resultados de backtest (trades.csv, metrics.json)
- `user_data/logs/` — logs
- `user_data/strategies/` — estrategias (reservado para futuro)
- `uorbtrade_context.txt` — especificación original de la estrategia ORB

## Comandos

```bash
.venv/bin/python -m pytest -q                    # tests
.venv/bin/python main.py download --since ... --until ...   # descargar OHLCV a user_data/data/
.venv/bin/python main.py backtest                 # backtest -> user_data/backtest_results/
```

## Reglas importantes

- No habilitar live trading sin verificar metadatos de Hyperliquid (stop/TP trigger, reduce-only, precisión, posición). Ver `live.py`.
- Live trading está bloqueado en `config.validate_config()` (solo `paper`/`backtest`).
- No commitear `.env`, `.venv/`, `results/`, `__pycache__/`, `.pytest_cache/`.
- Cualquier decisión de arquitectura nueva debe tener un ADR en `adr/`.
