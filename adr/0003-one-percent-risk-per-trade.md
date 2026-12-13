# ADR-0003: 1% of current equity risked per trade

**Date**: 2026-12-13
**Status**: accepted
**Deciders**: user, Claude Code

## Context

El vídeo no define una regla matemática única de tamaño de posición. Había que elegir cuánto arriesgar por operación para calcular la cantidad de contratos (`qty = riesgo_$ / |entrada - stop|`).

## Decision

Riesgo por operación = 1% del equity actual (no del capital inicial). El apalancamiento 10x es un tope de exposición, no un multiplicador del riesgo arriesgado. La fórmula incluye comisiones y slippage estimados en el presupuesto de riesgo.

## Alternatives Considered

### Alternative 1: 0.25% / 0.5% de equity
- **Pros**: Menor exposición, más operaciones sobrevivientes.
- **Cons**: El usuario eligió explícitamente 1%.
- **Why not**: Parámetro definido por el usuario, no por el sistema.

### Alternative 2: Monto fijo por operación
- **Pros**: Simple.
- **Cons**: No se adapta al equity cambiante ni a la distancia del stop.
- **Why not**: La distancia entrada-stop varía diariamente; un monto fijo quebraría la gestión de riesgo coherente.

## Consequences

### Positive
- La cantidad se ajusta al equity y a la volatilidad del rango (stop más lejano = menos cantidad).
- El 1% se calcula sobre equity actual, protegiendo en rachas perdedoras.

### Negative
- Con un stop muy lejano (rango amplio), la cantidad puede caer por debajo de `min_quantity` y la operación se rechaza (comportamiento intencional en `risk.py`).

### Risks
- El 1% es un parámetro elegido por el usuario, no una garantía de limitar pérdidas al 1% (slippage, gaps, financiación no modelada pueden superar el presupuesto).
