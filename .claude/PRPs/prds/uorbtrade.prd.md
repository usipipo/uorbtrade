# uorbtrade — ORB Trading Bot (Opening Range Breakout)

## Problem Statement

Operadores que siguen la estrategia ORB (Opening Range Breakout) de las tres veles previas a la apertura de Nueva York (09:30 ET) toman decisiones discretionales sujetas a error humano: entran por mecha sin cierre de cuerpo, mueven el stop por miedo o alargan el take profit por codicia, operan más de una vez por sesión, y no validan la estrategia con backtesting antes de arriesgar capital. El costo de no solucionarlo es pérdida de capital por falta de disciplina y ausencia de evidencia estadística de ventaja.

## Evidence

- `uorbtrade_context.txt`: especificación completa de la estrategia ORB (rango de 3 velas 09:15/09:20/09:25 NY, ruptura por cierre de cuerpo, stop en borde opuesto, TP 1:1, 1 operación por sesión, riesgo 1% del equity).
- `orb_bot/README.md`: límites documentados del backtest (sin funding rates, slippage y comisiones como placeholders, símbolos de Hyperliquid por verificar).
- Hipótesis sin validar: el horario ORB de NY aplicado a BTC (mercado 24/7) tiene ventaja estadística demostrable.

## Proposed Solution

Bot de trading independiente de Freqtrade en Python que automatiza la estrategia ORB sobre BTC/USDC perpetual en Hyperliquid: descarga velas 5m, calcula ORH/ORL por sesión NY, detecta la primera ruptura por cierre de cuerpo tras las 09:30, calcula tamaño de posición por riesgo del 1% del equity actual con stop en el borde opuesto del rango y take profit 1:1, y ejecuta backtesting cronológico sin lookahead bias (entrada al open de la vela siguiente a la señal). El trading en vivo está deshabilitado en v0.1 hasta verificar metadatos de Hyperliquid.

## Key Hypothesis

We believe that automating the ORB strategy with strict entry/exit rules and 1% risk per trade will produce a positive expectancy for users trading BTC perpetuals on Hyperliquid during the New York open. We'll know we're right when a backtest over 12+ months of 5-minute BTC data shows a profit factor > 1.2 and max drawdown < 15% after fees and slippage.

## What We're NOT Building

- Live order execution in v0.1 (`live.py` lanza RuntimeError intencionalmente) — requiere verificación previa de stop/TP trigger, reduce-only y precisión de Hyperliquid.
- Funding rates de perpétuos en el backtest (limitación documentada en README).
- Múltiples operaciones por sesión NY (regla del método original: 1 por sesión).
- Soporte para otros exchanges o símbolos que no sean BTC/USDC:USDC en Hyperliquid.
- Webserver, panel de control o pairlist (capa de Freqtrade descartada por sobreingeniería).

## Success Metrics

| Metric | Target | How Measured |
|--------|--------|--------------|
| Profit factor (backtest 12m+) | > 1.2 | `results/metrics.json` |
| Max drawdown | < 15% | `results/metrics.json` |
| Win rate | > 50% (equilibrio teórico 1:1 antes de costes) | `results/metrics.json` |
| Total trades (backtest) | ≥ 30 para significancia estadística | `results/trades.csv` |
| Tests passing | 100% | `.venv/bin/python -m pytest -q` |

## Open Questions

- [ ] ¿El símbolo `BTC/USDC:USDC` existe en la versión instalada de CCXT y su precisión de tamaño/margen?
- [ ] ¿Tiene ventaja estadística el horario ORB de NY aplicado a BTC (24/7) o conviene otro horario?
- [ ] ¿Cuáles son las comisiones reales y slippage medido de la cuenta de Hyperliquid (placeholders hoy: 0.05% taker, 2 bps slippage)?
- [ ] ¿Se añaden funding rates históricos antes de interpretar resultados de largo periodo?

---

## Users & Context

**Primary User**
- **Who**: Trader particular con cuenta en Hyperliquid, familiarizado con Python y con la estrategia ORB del vídeo de referencia.
- **Current behavior**: Ejecuta el ORB manualmente o no lo opera por falta de disciplina/backtesting.
- **Trigger**: Apertura de sesión de Nueva York (09:30 ET) con las tres velas previas completadas.
- **Success state**: El bot ejecuta la estrategia de forma consistente, registra trades y métricas, y el operador valida rentabilidad en backtest antes de considerar capital real.

**Job to Be Done**
When the three 5-minute candles before the New York open (09:15, 09:20, 09:25 ET) close, I want the bot to compute the opening range, detect the first body-confirmed breakout after 09:30, size the position at 1% risk, place stop at the opposite range edge and target at 1:1, and record the trade — so I can trade the ORB without emotional interference and validate it historically first.

**Non-Users**
- Operadores que quieren conectar capital real el día 1 (v0.1 no envía órdenes reales).
- Usuarios de futuros tradicionales (MGC, NQ) u otros exchanges — el bot está acoplado a Hyperliquid BTC/USDC:USDC.

---

## Solution Detail

### Core Capabilities (MoSCoW)

| Priority | Capability | Rationale |
|----------|------------|-----------|
| Must | Descarga de OHLCV 5m de BTC/USDC:USDC vía CCXT (Hyperliquid) | Fuente de datos para backtest |
| Must | Cálculo de ORH/ORL de las 3 velas NY 09:15-09:30 por sesión | Núcleo de la estrategia ORB |
| Must | Detección de ruptura por cierre de cuerpo tras 09:30, 1 señal/sesión | Regla de entrada del método original |
| Must | Tamaño de posición por 1% de equity actual, stop en borde opuesto, TP 1:1 | Gestión de riesgo del vídeo |
| Must | Backtest cronológico sin lookahead bias (entrada open vela siguiente) | Validación histórica honesta |
| Must | Tests pytest con cobertura de estrategia y riesgo | Evitar regresiones |
| Should | Persistencia de estado de sesión (JSON) para recuperación tras reinicio | `tracking.py` |
| Could | Paper trading loop continuo con estado persistente | Paso intermedio antes de live |
| Won't | Órdenes reales en v0.1 | Riesgo sin verificación de Hyperliquid |
| Won't | Soporte multi-exchange o multi-símbolo | Fuera de alcance v0.1 |

### MVP Scope

Descargar histórico de BTC 5m, ejecutar backtest, generar `results/trades.csv` y `results/metrics.json`, con todos los tests pasando. Sin ejecución en vivo.

### User Flow

1. Usuario define rango de fechas en `main.py download`.
2. Se descargan velas 5m de BTC/USDC:USDC a `data/BTC_USDC_5m.csv`.
3. Usuario ejecuta `main.py backtest`.
4. Se generan `results/trades.csv` (operaciones) y `results/metrics.json` (métricas).
5. Usuario revisa profit factor, drawdown y win rate para decidir si avanza a paper trading.

---

## Technical Approach

**Feasibility**: HIGH — el código ya existe y los 5 tests pasan con Python 3.14.5.

**Architecture Notes**
- Motor Python independiente (ADR-0001), sin dependencia de Freqtrade.
- Módulos: `strategy.py`, `risk.py`, `data.py`, `backtest.py`, `cli.py`, `paper.py`, `live.py`, `tracking.py`.
- Zona horaria `America/New_York` con conciencia de DST (ADR-0008).
- Live trading deshabilitado por diseño (ADR-0009).

**Technical Risks**

| Risk | Likelihood | Mitigation |
|------|------------|------------|
| Símbolo o precisión de Hyperliquid no coincide con CCXT | M | Verificar metadatos antes de habilitar live |
| ORB de NY sin ventaja en BTC 24/7 | M | Backtest de 12+ meses antes de decidir |
| Funding rates no modelados distorsionan largo periodo | L | Añadir funding como siguiente paso (README) |
| Slippage/comisiones placeholder inexactos | M | Reemplazar con valores reales de la cuenta |

---

## Implementation Phases

| # | Phase | Description | Status | Parallel | Depends | PRP Plan |
|---|-------|-------------|--------|----------|---------|----------|
| 1 | Foundation & validation | Proyecto extraído, venv Python 3.14.5, tests verdes, ADR, AGENTS.md, git commit | complete | - | - | - |
| 2 | Backtest run & review | Ejecutar backtest sobre histórico real, revisar métricas, validar sin lookahead bias | pending | - | 1 | - |
| 3 | Paper trading loop | Ejecutor paper continuo con persistencia de estado (`tracking.py`) | pending | - | 2 | - |
| 4 | Live readiness | Verificar metadatos Hyperliquid, habilitar órdenes con stop/TP y emergency-close | pending | - | 3 | - |

### Phase Details

**Phase 1: Foundation & validation**
- **Goal**: Proyecto base funcionando y testeado.
- **Scope**: Código extraído del ZIP, venv, dependencias, tests, ADR, git commit.
- **Success signal**: `pytest -q` pasa y `git log` muestra el commit inicial.

**Phase 2: Backtest run & review**
- **Goal**: Ejecutar backtest real y validar métricas.
- **Scope**: Descargar OHLCV, correr `main.py backtest`, revisar `results/metrics.json`.
- **Success signal**: Profit factor, drawdown y win rate documentados.

**Phase 3: Paper trading loop**
- **Goal**: Ejecución simulada continua con estado persistente.
- **Scope**: Usar `tracking.py` y `paper.py` para persistir estado de sesión.
- **Success signal**: Estado recuperable tras reinicio sin recomputar desde cero.

**Phase 4: Live readiness**
- **Goal**: Verificar integración con Hyperliquid antes de órdenes reales.
- **Scope**: Metadatos de mercado, stop/TP trigger, reduce-only, precisión, emergency-close.
- **Success signal**: `live.py` puede habilitarse de forma segura.

### Parallelism Notes

Las fases son secuenciales: cada una depende de la validación de la anterior (no se puede hacer paper sin backtest validado, ni live sin paper).

---

## Decisions Log

| Decision | Choice | Alternatives | Rationale |
|----------|--------|--------------|-----------|
| Execution engine | Python independiente | Freqtrade IStrategy | Menos capas, ajuste al alcance ORB (ADR-0001) |
| Market | BTC/USDC:USDC Hyperliquid | MGC/NQ futuros, ETH | Infraestructura previa del usuario (ADR-0002) |
| Risk per trade | 1% equity actual | 0.25%/0.5%/monto fijo | Parámetro definido por el usuario (ADR-0003) |
| Leverage | 10x tope de exposición | x1/x5 | Tope, no multiplicador de riesgo (ADR-0004) |
| Stop loss | Borde opuesto del rango | % fijo | Derivado del ORB, no arbitrario (ADR-0005) |
| Take profit | 1:1 desde entrada | Sin TP fijo | Coincide con vídeo (ADR-0006) |
| Trades per session | Máximo 1 | Sin límite | Método original del vídeo (ADR-0007) |
| Timezone | America/New_York (DST-aware) | UTC fija | Correcto en cambio de hora EE.UU. (ADR-0008) |
| Live trading | Deshabilitado v0.1 | Órdenes reales ahora | Sin verificación de Hyperliquid (ADR-0009) |

---

## Research Summary

**Market Context**
La estrategia ORB se presenta en un vídeo de referencia con ejemplos en futuros de oro (MGC1) y Nasdaq. El usuario opera previamente BTC/USDC:USDC en Hyperliquid. No hay evidencia publicada de ventaja del ORB de NY aplicado a BTC 24/7 — debe validarse con backtest propio.

**Technical Context**
El código base ya existe y está testeado (5 tests pasando). Dependencias: `ccxt`, `pandas`, `numpy`, `python-dotenv`, `PyYAML`, `pytest`. Python 3.14.5 en venv. Backtest modela entrada al open de la vela siguiente, slippage adverso, comisiones taker ambas caras, y stop-first en barra intrabar ambigua.

---

*Generated: 2026-12-13*
*Status: DRAFT - needs validation*
