# ADR-0007: Maximum one trade per New York session

**Date**: 2026-12-13
**Status**: accepted
**Deciders**: user, Claude Code

## Context

El vídeo describe una ruptura por sesión de Nueva York. Había que decidir si permitir múltiples rupturas en un mismo día.

## Decision

Máximo una operación por sesión NY. Tras una señal tomada, `taken = True` bloquea el resto de la sesión en `build_orb_signals`; el backtest salta al `exit_i + 1` tras cerrar la operación.

## Alternatives Considered

### Alternative 1: Múltiples operaciones por sesión
- **Pros**: Más oportunidades de trading.
- **Cons**: Se desvía del método del vídeo (una ruptura por apertura) y aumenta exposición correlacionada al mismo día.
- **Why not**: Fiel al método ORB original.

### Alternative 2: Una operación por dirección (long y short el mismo día)
- **Pros**: Captura ambas direcciones.
- **Cons**: Complica la lógica y no está en el vídeo.
- **Why no**: Sobreingeniería para v0.1.

## Consequences

### Positive
- Simple, predecible, fácil de auditar: una operación, una sesión, un resultado.
- Evita sobreexposición intradía.

### Negative
- Si la primera operación de la sesión perdedora, no hay segunda oportunidad ese día (por diseño).

### Risks
- Ninguno adicional; es una restricción de negocio intencional.
