# ADR-0004: 10x leverage as exposure cap, not risk multiplier

**Date**: 2026-12-13
**Status**: accepted
**Deciders**: user, Claude Code

## Context

Se necesitaba un valor de apalancamiento para calcular el margen requerido y el tope de notional. El apalancamiento no debe usarse para aumentar el riesgo permitido, solo para reducir el margen necesario.

## Decision

Apalancamiento objetivo 10x como tope máximo de exposición (`max_leverage: 10.0`, `leverage: 10.0` en config). El riesgo se rige por el 1% de equity y la distancia al stop; el apalancamiento solo limita `qty_by_margin = max_notional / entry`.

## Alternatives Considered

### Alternative 1: x1 (sin apalancamiento)
- **Pros**: Máxima simplicidad, margen = notional.
- **Cons**: El usuario eligió x10; requiere más capital para el mismo tamaño.
- **Why not**: Parámetro definido por el usuario.

### Alternative 2: x5
- **Pros**: Compromiso intermedio.
- **Cons**: El usuario eligió x10.
- **Why not**: Parámetro definido por el usuario.

## Consequences

### Positive
- Menor margen necesario para abrir la posición.
- El tope de margen (`max_margin_fraction: 0.95`) evita usar casi todo el equity como margen.

### Negative
- Con perpétuos, el apalancamiento aumenta la exposición al funding y a liquidación si el stop no se respeta en el exchange.

### Risks
- `build_position_plan` valida `leverage <= max_leverage`, pero el exchange puede imponer márgenes diferentes; hay que verificar contra metadatos reales de Hyperliquid antes de órdenes reales.
