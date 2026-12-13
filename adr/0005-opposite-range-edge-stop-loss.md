# ADR-0005: Opposite range edge as stop loss

**Date**: 2026-12-13
**Status**: accepted
**Deciders**: user, Claude Code

## Context

El vídeo sugiere "proteger el rango" pero no establece una regla matemática única para el stop. Había que elegir un nivel concreto para calcular cantidad y target.

## Decision

Stop loss = borde opuesto del rango de apertura: ORL para long, ORH para short. Es una interpretación operativa inicial, no una regla universal del método ORB.

## Alternatives Considered

### Alternative 1: Stop porcentual fijo (ej. 1% de entrada)
- **Pros**: Simple, independiente del rango.
- **Cons**: No guarda relación con la estructura del rango que define la estrategia; un rango amplio hace el stop demasiado ajustado y viceversa.
- **Why not**: El stop debe derivarse del rango ORB, no de un porcentaje arbitrario.

### Alternative 2: Stop bajo el mínimo de la vela de ruptura
- **Pros**: Más cercano a la entrada.
- **Cons**: No protege el rango completo; una reversión dentro del rango pero fuera de la vela de ruptura no se corta.
- **Why not**: Menos alineado con "proteger el rango".

## Consequences

### Positive
- Stop derivado directamente del rango ORB; distancia entrada-stop varía con el rango.
- Simétrico: long usa ORL, short usa ORH.

### Negative
- Si el rango es muy amplio, el stop queda lejos y la cantidad calculada por riesgo puede ser muy pequeña (o rechazada por `min_quantity`).

### Risks
- Es una suposición explícita del implementador; el vídeo no la define. Revalidar con backtest si este stop da ventaja.
