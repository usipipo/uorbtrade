# ADR-0009: Live trading intentionally disabled in v0.1

**Date**: 2026-12-13
**Status**: accepted
**Deciders**: user, Claude Code

## Context

El backtester y el descargador de datos públicos son utilizables, pero enviar órdenes reales a Hyperliquid requiere verificar trigger/stop order parameters, position mode, market metadata, precisión y semántica reduce-only contra la versión instalada de CCXT y la cuenta objetivo.

## Decision

`live.py` deshabilita deliberadamente la ejecución en vivo: `refuse_live_trading()` lanza `RuntimeError` si se intenta. `config.validate_config()` rechaza modos que no sean `paper` o `backtest`. La clave privada y la wallet address se esperan solo en `.env` (no commitado), y `.env.example` las deja vacías.

## Alternatives Considered

### Alternative 1: Habilitar órdenes reales ahora con un adapter mínimo
- **Pros**: Listo para operar real.
- **Cons**: Sin verificación de stop/TP trigger, reduce-only, precisión y posición de Hyperliquid; riesgo de pérdida de fondos.
- **Why not**: Bloqueado deliberadamente hasta verificar la integración de órdenes condicionadas.

### Alternative 2: Solo paper trading sin persistencia
- **Pros**: Sin riesgo.
- **Cons**: No se recupera el estado tras reinicio; se añade `tracking.py` para persistir estado de sesión.
- **Why not**: `tracking.py` cubre la persistencia sin enviar órdenes.

## Consequences

### Positive
- Sin riesgo de pérdida de capital en v0.1.
- El usuario puede validar con backtest y paper antes de considerar dinero real.

### Negative
- No hay ejecución en vivo; cualquier operación real requiere cambiar `live.py` y `config.validate_config()` tras pruebas.

### Risks
- Al habilitar live trading después, hay que revisar trigger/stop order parameters, position mode, market metadata, precisión, reduce-only y emergency-close (lista en `live.py`).
