# ADR-0006: 1:1 take profit measured from actual entry

**Date**: 2026-12-13
**Status**: accepted
**Deciders**: user, Claude Code

## Context

El vídeo usa relación riesgo-beneficio 1:1 en los ejemplos. Había que definir cómo se calcula el target desde la entrada modelada.

## Decision

Take profit = entrada ± (distancia entrada-stop) × reward_risk, con `reward_risk: 1.0`. La entrada modelada en backtest es el open de la vela siguiente a la señal (con slippage adverso), no el cierre de la vela de señal.

## Alternatives Considered

### Alternative 2: TP fijo sin relación con el stop
- **Pros**: Simple.
- **Cons**: Rompe la simetría 1:1 del vídeo.
- **Why not**: El usuario eligió 1:1.

### Alternative 3: Sin take profit fijo (salir por señal opuesta)
- **Pros**: Deja correr ganancias.
- **Cons**: No coincide con la regla del vídeo ("cerrar automáticamente al objetivo").
- **Why not**: Desviación del método original sin justificación.

## Consequences

### Positive
- Simétrico con el stop: 1R de ganancia potencial por 1R de riesgo.
- Fácil de interpretar en métricas (win rate de equilibrio teórico ~50% antes de costes).

### Negative
- En perfpetuos 24/7, el target puede tocarse en cualquier hora, no solo en la sesión NY; el backtest cierra forzosamente al cierre de la sesión NY si no se toca ningún nivel (modelado intencional).

### Risks
- El target 1:1 es una interpretación del vídeo, no una garantía de rentabilidad.
