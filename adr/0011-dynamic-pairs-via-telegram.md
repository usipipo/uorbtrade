# ADR-0011: Pares tradables dinámicos vía Telegram (/addpair, /removepair)

**Date**: 2026-12-14
**Status**: accepted
**Deciders**: user, Claude Code

**Supersedes:** pair_whitelist estático leído solo al arranque en `trade_commands.py`; sin forma de agregar/quitar pares sin reiniciar el proceso.
**Linked from:** `orb_bot/bot/live.py` (run_live refresca get_pairs() cada ciclo), `orb_bot/bot/telegram_bot.py` (handlers /addpair /removepair), `orb_bot/bot/pair_state.py` (nuevo módulo).
**User instruction:** "revisad el cofigo del proyecto revisad arwuitecyura del codebase y orgsnizacion del mismo. /ponytail:ponytail /ponytail:ponytail-audit /code-review /codebase-design /ecc:architecture-decision-records /ecc:brand-discovery /karpathy-guidelines" (aplicar recomendaciones senior de ponytail, incluida documentación de decisiones de arquitectura como ADR).

## Context

El bot opera con `exchange.pair_whitelist` estático leído una vez al arranque en
`trade_commands.py`. Para agregar o quitar un par sin reiniciar el proceso (y
sin editar `config.yaml` a mano) se necesitan comandos Telegram `/addpair` y
`/removepair` que persistan el cambio y surtan efecto en el siguiente ciclo de
trading.

## Decision

- Crear `orb_bot/bot/pair_state.py` con `get_pairs()`, `add_pair()`,
  `remove_pair()` y `_save_pairs()`. Lee/escribe directamente
  `exchange.pair_whitelist` en `user_data/config/config.yaml` vía PyYAML (no
  usa `load_config` para evitar volcar credenciales de `.env` al archivo de
  config).
- Añadir handlers `/addpair` y `/removepair` en
  `orb_bot/bot/telegram_bot.py` que llamen a `pair_state`.
- En `orb_bot/bot/live.py`, `run_live()` llama a `get_pairs()` al inicio de
  cada ciclo del `while True`, así los cambios surten efecto sin reiniciar.

## Alternatives Considered

### Alternative 1: Leer pair_whitelist con load_config() en pair_state
- **Pros**: Reutiliza la infraestructura de config existente.
- **Cons**: `load_config()` aplica env-overrides (`UORBTRADE__*` desde `.env`)
  y `validate_config()`, que exigiría credenciales de exchange incluso para
  solo leer/escribir la lista de pares. Además inyectaría valores de `.env`
  (token Telegram, claves privadas) si se volcara el config modificado.
- **Why not**: Riesgo de escribir credenciales en texto claro en `config.yaml`
  y fallos de validación innecesarios.

### Alternative 2: Pares solo en memoria (sin persistir)
- **Pros**: Simples, sin escritura de archivos.
- **Cons**: Un reinicio del servicio systemd borra los pares agregados vía
  Telegram.
- **Why not**: El usuario quiere que `/addpair` persista entre reinicios.

## Consequences

### Positive
- `/addpair` y `/removepair` funcionan en caliente, sin reiniciar el bot.
- `config.yaml` nunca contiene credenciales (solo la lista de pares).
- `live.py` ya refrescaba pares cada ciclo; solo se conecta a `pair_state`.

### Negative
- `pair_state.py` duplica la lectura YAML que hace `config.py` (separación
  intencional: uno lee config con env-overrides, el otro lee/escribe YAML
  crudo para no tocar credenciales).
- El estado de trades abiertos (`_open_trades` en `live.py`) sigue en
  memoria y no sobrevive un reinicio.

### Risks
- Escritura concurrida de `config.yaml` si varios procesos editan pares a la
  vez (mitigación: un solo proceso systemd; Telegram handlers son el único
  escritor además del bot).
