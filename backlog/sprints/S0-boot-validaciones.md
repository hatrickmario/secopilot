# S0-boot: validaciones V1 a V10 (primera pasada)

Fecha: 2026-12-11. ADR-007 §15.3.

Esta es una **primera pasada**, hecha desde una sesión de Claude Code en la nube con subagentes de sonda. No la
hizo el entorno de los ingenieros. Lo que depende del cliente se repite en el Mac con la versión de Claude Code
que fije el perfil, antes de dar el resultado por bueno. El recorrido completo de S0-boot (planning, run, compuertas,
merge y close) necesita la factory en `master`: los PR #17, #21 y #22 fusionados.

| ID | Resultado aquí | Evidencia | Qué se hace |
|---|---|---|---|
| V1 | **Falla** | Un subagente no tiene la herramienta `Agent` (ni `SendMessage`). No puede lanzar ni reanudar subagentes | Si se confirma en el Mac: `orchestration_mode: B`. La sesión principal orquesta con `sprint-run` |
| V2 | Sin probar | Los hooks del repositorio no se cargan en esta sesión y el CLI no tiene sesión iniciada en el contenedor | Repetir en el Mac con un hook que registre la entrada (ver abajo) |
| V3 | **Pasa** | La herramienta `Agent` acepta `model` y `effort` en cada llamada | Relanzar con otro modelo o effort por parámetro; `dev-escalated.md` se mantiene por claridad |
| V4 | **Falla** | No hay `SendMessage`. Cada llamada a `Agent` empieza de cero | Alternativa del ADR: un worker nuevo por historia, con un resumen del lote en el prompt |
| V5 | **Falla** | El agente `tester` solo recibe las herramientas de su lista (Read, Edit, Write, Bash), pero los patrones `Bash(...:*)` no se aplican: `ls /` y `curl` se ejecutaron | Restringir por tipo de agente en `safe-bash` (necesita V2) y confiar en la CI |
| V6 | Pasa, con matiz | `git -C .worktrees/lote-1 …` y `uv run --directory .worktrees/lote-1/backend …` funcionan. Pasa porque nada se restringe (V5) | Repetir en el Mac con los permisos efectivos. Efecto secundario: `uv run` crea un `.venv` por worktree |
| V7 | Pasa | Un subagente general tiene `Skill` y `code-review` aparece como invocable | `gate-review` puede lanzar `/code-review` desde un subagente; en plan B lo lanza la sesión principal |
| V8 | **Falla en parte** | `protect-gold` bloquea las rutas literales, los patrones de nombre, el nombre de la carpeta en rutas relativas y `$SECOPILOT_GOLD_DIR`. No ve una ruta construida en tiempo de ejecución: `cat $(ls -d /tmp/g*o)/x.txt` o `find … -exec cat`. Las reglas `deny` de `settings.local.json` siguen sin probar | Alternativa del ADR: los agentes corren donde la carpeta no es legible. Por ejemplo, otro usuario del sistema o un contenedor sin ese montaje, o el sandbox de Bash de Claude Code si deniega la lectura de esa ruta (por verificar) |
| V9 | Sin probar | Hace falta un evento `labeled` real | Prueba en el PR #21: el autor pone `hitl-approved` y `protected-diff` debe fallar con «la puso el propio autor». Es además uno de los tres PR de ejemplo del criterio de S0-03 |
| V10 | **Falla** | Ninguna herramienta expone el uso de la ventana de 5 h | Alternativa del ADR: el ingeniero que lanzó el run decide cuándo dejar de empezar historias |

## Cómo repetir V2 en el Mac

1. Añade en `.claude/settings.local.json` un hook `PreToolUse` con matcher `*` que guarde la entrada:
   `cat >> /tmp/entrada-hooks.jsonl`.
2. Desde una sesión, lanza un subagente `tester` que haga un `Read` de cualquier archivo.
3. Mira si la línea de ese `Read` en `/tmp/entrada-hooks.jsonl` trae `agent_type` (o `agent_id`).

Si lo trae, `enforce-contact-set` ya restringe al tester y al dev, y `safe-bash` puede filtrar por tipo de agente (V5).

## Cambios que esto pide (para S0-14)

- `orchestration_mode: B` en el perfil si V1 se confirma.
- V4: `implement-story` y `sprint-orchestrator` dicen «reanudar con `SendMessage`». Pasan a «lanzar un worker nuevo
  con el resumen del lote».
- V8: el aislamiento del sistema de archivos pasa a ser la garantía del gold set. El hook queda como primera línea.
