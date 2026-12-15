# ADR-0012: Backtest multi-par estilo Freqtrade (--all-pairs)

**Date**: 2026-12-14
**Status**: accepted
**Deciders**: user, Claude Code

## Context

El comando `backtest` solo soportaba un CSV único (`--csv`). El usuario quiere
ejecutar el backtest sobre todos los pares de `exchange.pair_whitelist` (14
pares replicados de ftrade) con un solo comando, imprimiendo un resumen
consolidado — igual que `freqtrade backtest` itera sobre el pairlist.

## Decision

- Añadir opción CLI `--all-pairs` en `cli_options.py` y `ARGS_BACKTEST` en
  `arguments.py`.
- En `backtest_commands.py`, `start_backtest()` detecta `all_pairs=True`,
  itera `pair_whitelist`, carga cada CSV desde
  `user_data/data/<PAIR>_5m.csv`, ejecuta `run_backtest()` por par, guarda
  resultados por par en `user_data/backtest_results/<PAIR>/`, e imprime una
  tabla consolidada con trades/WR/retorno/PnL/DD/PF por par y totales globales.
- El modo single-file `--csv` se mantiene sin cambios.
- El helper `_persist_trades_to_sqlite()` elimina la duplicación de persistencia
  SQLite entre el modo multi-par y el modo single-file.

## Alternatives Considered

### Alternative 1: Script separado `run_backtest_all.py`
- **Pros**: No toca el CLI principal.
- **Cons**: Otro punto de entrada que mantener; no sigue el patrón freqtrade
  de un solo comando `backtest` con flags.
- **Why not**: El script temporal ya se creó y se borró; mejor integrar en el
  CLI existente.

### Alternative 2: Backtest de todos los pares en un único DataFrame concatenado
- **Pros**: Una sola ejecución de `run_backtest()`.
- **Cons**: `run_backtest()` asume una sesión NY por DataFrame; mezclar pares
  rompe la lógica de 1 trade/sesión y el cálculo de métricas por par.
- **Why not**: Cada par necesita su propio backtest independiente.

## Consequences

### Positive
- Un comando (`main.py backtest --all-pairs`) cubre todo el pairlist.
- Resumen consolidado legible en terminal; resultados detallados por par en
  disco.
- Reuso de `run_backtest()` y `save_backtest()` sin duplicar lógica de trading.

### Negative
- Hiperliquid vía CCXT solo devuelve las 500 velas más recientes (~1.7 días),
  así que cada par tiene ~2 trades (una sesión NY cada uno); no es
  estadísticamente significativo.
- Los pares `XYZ-*` (acciones) no se han verificado independientemente contra
  Hyperliquid; el usuario confirma que son válidos en su mercado.

### Risks
- Si falta el CSV de un par, se salta con aviso y continúa con los demás.
