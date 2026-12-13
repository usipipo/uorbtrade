# ADR-0010: Almacenar resultados de trades en SQLite

**Date**: 2026-12-13
**Status**: accepted
**Deciders**: user, Claude Code

## Context

El backtester escribe resultados en `user_data/backtest_results/` como `trades.csv`, `metrics.json` y los reportes `daily_report.csv`, `weekly_report.csv`, `monthly_report.csv`. Los archivos planos no permiten consultar histórico, acumular resultados de múltiples ejecuciones ni hacer agregados de rendimiento (ganancias, win rate, drawdown) a lo largo del tiempo sin re-leer y re-procesar CSV.

## Decision

Añadir una capa de almacenamiento en SQLite (`orb_bot/store.py`) que persista en `user_data/data/uorbtrade.db`:

- Tabla `trades`: una fila por operación ejecutada (entrada, salida, PnL neto, razón de salida, fecha/hora, lado, cantidad, precio, etc.).
- Tabla `backtest_runs`: una fila por ejecución de backtest con métricas agregadas (equity inicial/final, PnL neto, win rate, profit factor, drawdown, fecha de ejecución).
- Tabla `trade_reports`: filas por periodo (día/semana/mes) con agregados de PnL, trades y wins.

`store.py` expone `save_trade(trade: dict)`, `save_run(metrics: dict)` y `save_report(rows: list[dict], freq: str)`. La escritura en CSV/JSON de `save_backtest` se mantiene por compatibilidad; SQLite es el almacén de verdad para consultas históricas.

## Alternatives Considered

### Alternative 1: Seguir solo con archivos CSV/JSON
- **Pros**: Sin nueva dependencia; simple de inspeccionar a mano.
- **Cons**: No hay consultas SQL; acumular histórico requiere leer múltiples archivos y re-agregar en memoria; difícil de consultar performance agregada.
- **Why not**: No cumple el requerimiento de guardar trades, ganancias y performance en una base consultable.

### Alternative 2: PostgreSQL u otra base externa
- **Pros**: Escalable, cliente-servidor.
- **Cons**: Requiere servidor externo, credenciales, conexión de red; excesivo para un bot de un usuario que corre localmente.
- **Why not**: Sobreingeniería para el uso actual (un usuario, un ejecutable local).

### Alternative 3: SQLite embebido (elegido)
- **Pros**: Sin servidor, sin dependencias nuevas (sqlite3 está en la stdlib de Python), archivo único en `user_data/data/`, consultas SQL simples, ACID.
- **Cons**: Un solo escritor a la vez; no apto para múltiples procesos concurrentes.
- **Why not**: N/A — es la opción seleccionada.

## Consequences

### Positive
- Los trades, ganancias y métricas de performance quedan persistidos y consultables por SQL.
- Se acumulan ejecuciones sin perder histórico.
- `sqlite3` es stdlib: no añade dependencias al `requirements.txt`.

### Negative
- Se añade un nuevo módulo (`store.py`) y una nueva dependencia del esquema de base de datos.
- Solo un proceso puede escribir a la vez (aceptable para uso local de un usuario).

### Risks
- El archivo `.db` no debe commitearse a git (añadir a `.gitignore`).
- Si el esquema evoluciona, se necesitará migración manual del archivo `.db` (no hay ORM con migraciones).
