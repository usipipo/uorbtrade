# ADR-0002: BTC/USDC perpetual on Hyperliquid as the market

**Date**: 2026-12-13
**Status**: accepted
**Deciders**: user, Claude Code

## Context

La estrategia ORB del vídeo usa futuros tradicionales (MGC oro, NQ Nasdaq) con apertura de sesión definida. La infraestructura previa del usuario operaba BTC/USDC:USDC en Hyperliquid, que opera 24/7 sin apertura formal. Había que elegir el mercado para el bot v0.1.

## Decision

Operar BTC/USDC perpetual en Hyperliquid (símbolo CCXT `BTC/USDC:USDC`, tipo `swap`), velas 5m, horario de referencia Nueva York (apertura 09:30 ET). Se aplica el horario ORB de NY a Bitcoin aunque opere 24/7; hay que demostrar estadísticamente que ese periodo tiene ventaja.

## Alternatives Considered

### Alternative 1: MGC / NQ futuros tradicionales
- **Pros**: Apertura de sesión real, coincide con el vídeo original.
- **Cons**: No es la infraestructura previa del usuario; requiere cuenta de futuros tradicional, no Hyperliquid.
- **Why not**: El usuario tiene infraestructura Hyperliquid y quiere BTC.

### Alternative 2: ETH/USDC en Hyperliquid
- **Pros**: Mismo exchange, perpétuo, 24/7.
- **Cons**: El usuario eligió BTC; el contexto previo apunta a BTC.
- **Why not**: Decisión del usuario sobre el activo.

## Consequences

### Positive
- Reusa la infraestructura y CCXT del usuario.
- Datos públicos de OHLCV sin API key para backtest.

### Negative
- Bitcoin no tiene apertura de sesión real; el ORB de NY es una convención, no una estructura de mercado. Puede no tener ventaja estadística.
- Funding rates de perpétuo no se modelan aún (limitación conocida, documentada en README).

### Risks
- El símbolo `BTC/USDC:USDC` y su precisión de tamaño/margen deben verificarse contra metadatos reales de Hyperliquid antes de órdenes reales (limitación documentada en `live.py`).
