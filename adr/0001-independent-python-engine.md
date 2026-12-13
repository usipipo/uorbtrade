# ADR-0001: Independent Python engine instead of Freqtrade

**Date**: 2026-12-13
**Status**: accepted
**Deciders**: user, Claude Code

## Context

El proyecto ORB necesitaba un motor de ejecución, backtesting y gestión de órdenes. Freqtrade estaba disponible en el entorno (`ftrade/`) pero añade capas (config, estrategias IStrategy, pairlist, webserver) que el ORB no necesita para su primera versión. El usuario confirmó "Motor python; mercado btc; riesgo por operación 1%; apalancamiento objetivo x10" y "implementación independiente de Freqtrade".

## Decision

Construir el bot como paquete Python independiente (`orb_bot/`) con módulos propios: `strategy.py`, `risk.py`, `data.py`, `backtest.py`, `cli.py`, `paper.py`, `live.py`. No se importa nada de `ftrade/`.

## Alternatives Considered

### Alternative 1: Freqtrade strategy (IStrategy)
- **Pros**: Backtesting, webserver, pairlist, gestión de órdenes ya resueltos.
- **Cons**: Capas innecesarias para un bot de una sola sesión, un símbolo, un timeframe; curva de aprendizaje y configuración ajena al dominio ORB.
- **Why not**: Sobreingeniería para el alcance actual (backtest + paper de una estrategia, un mercado).

## Consequences

### Positive
- Código pequeño y legible; cada módulo tiene un solo trabajo.
- Sin dependencia de la versión o API de Freqtrade.

### Negative
- Hay que reimplementar descarga de OHLCV, backtest y persistencia (ya hecho en `data.py`/`backtest.py`).
- No hay webserver ni panel de control de serie.

### Risks
- Nada que ya exista en `ftrade/` se reutiliza; si el usuario quiere migrar a Freqtrade después, hay que reescribir la capa de ejecución.
