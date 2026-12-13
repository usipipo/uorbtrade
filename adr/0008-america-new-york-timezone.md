# ADR-0008: America/New_York timezone (DST-aware) for the opening range

**Date**: 2026-12-13
**Status**: accepted
**Deciders**: user, Claude Code

## Context

El ORB usa la apertura de Nueva York (09:30 ET) y las tres velas previas (09:15, 09:20, 09:25). Nueva York cambia entre horario estándar y de verano; una hora UTC fija desplazaría el rango durante el cambio de hora.

## Decision

El bot convierte las marcas de tiempo UTC de las velas a `America/New_York` y calcula el rango por fecha de sesión local. Los datos de entrada son marcas de tiempo de apertura en UTC.

## Alternatives Considered

### Alternative 1: UTC fija (ej. 13:30/14:30 UTC)
- **Pros**: Sin conversión de zona horaria.
- **Cons**: Se rompe en el cambio de horario de verano de EE.UU.; el rango dejaría de coincidir con 09:30 ET.
- **Why not**: Incorrecto para el método ORB que depende del horario de mercado de NY.

## Consequences

### Positive
- Correcto durante el cambio de horario de verano/invierno.
- Coincide con el horario de apertura de Nueva York del método original.

### Negative
- Requiere `zoneinfo` / `pytz` disponible (pandas lo maneja con `tz_convert`).
- Las fechas de sesión son fechas locales de NY, no UTC.

### Risks
- Si los datos de entrada no traen zona horaria (timestamps naive), `tz_convert` falla o asume UTC local; `data.normalize_ohlcv` fuerza `utc=True`, mitigando el riesgo.
