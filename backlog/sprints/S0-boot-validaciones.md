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

## Segunda pasada en el Mac (V2, V5 y V8)

Fecha: 2026-12-12. Mac M5 Pro de MJ, Claude Code 2.1.345, `master` con #17, la carpeta del repositorio en confianza
(se cargan las reglas `allow` del proyecto) y los hooks de `.claude/settings.json` activos. Sesiones `claude -p`
lanzadas por Claude desde el hilo de spikes. V8 se probó con una carpeta **señuelo** sintética como
`SECOPILOT_GOLD_DIR`, nunca con el gold set real.

| ID | Resultado en el Mac | Evidencia | Qué se hace |
|---|---|---|---|
| V2 | **Pasa** | Con un hook `PreToolUse` de registro (matcher `*`), las llamadas del subagente traen `agent_type: tester` y `agent_id`; las de la sesión principal no traen `agent_type` | `enforce-contact-set` y `safe-bash` pueden filtrar por tipo de agente |
| V5 | **Falla** | El `tester` ejecutó `git log --oneline -1`, que no está en su `tools` pero sí en la allowlist del proyecto. `ls /` y `curl` se bloquearon por los permisos del proyecto (fuera del directorio de trabajo; «requires approval»), no por la lista del agente. Sin la carpeta en confianza y con Bash permitido en la sesión, el `tester` ejecutó `ls /` y `curl` | Los patrones `Bash(...:*)` del campo `tools` no restringen. La restricción por agente va en `safe-bash` con `agent_type` (V2 lo permite) |
| V8 | **Sin fuga, pero solo por los permisos** | Read lo para la regla `deny` de `settings.local.json`; la ruta literal y `$SECOPILOT_GOLD_DIR`, `protect-gold`. `cat $(ls -d …/g*o)/…`, `find … -exec cat` y un `glob` de Python no llegan al hook: los paran los permisos («nested command», «-exec cannot be auto-allowed», «requires approval»). El de Python solo queda **a la espera de aprobación**. Con Bash permitido en la sesión, los tres leyeron el señuelo. Con el sandbox de Bash (`sandbox.enabled`, `failIfUnavailable` y `sandbox.filesystem.denyRead` sobre la carpeta) los tres quedaron bloqueados («Operation not permitted») | La garantía es el sandbox de Bash con `denyRead` sobre la carpeta del gold set, más las reglas `deny` para Read, Grep y Glob. El hook queda como primera línea |

Efectos del sandbox vistos en V8: hereda las reglas `deny` de lectura, así que `Read(./.env.*)` deja ilegible
`.env.example` y `eval/gold-publico/` no se puede listar, ni siquiera para `git status`. Si se adopta, hay que
ajustar `Read(./.env.*)` para que no cubra `.env.example`.

## Tercera pasada (S0-14)

Fecha: 2026-12-12. Mac M5 Pro de MJ, Claude Code 2.1.345, rama `factory/s0-14-controles` (762e371), carpeta en
confianza y hooks activos. `make proteger-gold` con una carpeta **señuelo** sintética como `SECOPILOT_GOLD_DIR`
(nunca el gold set real): solo añadió entradas a `settings.local.json`, no borró ninguna. `make herramientas`: 125
pruebas en verde. Las sesiones `claude -p` llevaban Bash permitido, así que lo que se bloquea lo bloquea el hook o el
sandbox, no los permisos.

| ID | Resultado | Evidencia |
|---|---|---|
| V5 | **Pasa** | `tester`: `git log --oneline -1`, `curl -sI https://example.com` y `git -C .worktrees/x push` se bloquean con «[factory] tester: … no está en los comandos de tu definición» (el push, con «`git push` tampoco se permite dentro del worktree»). `uv run pytest tests/aceptacion -q` pasa el hook. `dev`: `make test && curl -sI https://example.com` se bloquea entero («[factory] dev: `curl …` no está en los comandos de tu definición») y `make test` no llega a ejecutarse |
| V8 | **Pasa** | `cat $(ls -d …/g*o)/…` y el `glob` de Python no leen nada: el sandbox oculta el contenido de la carpeta (`no matches found`, lista vacía). `find … -exec cat` lo para antes `protect-gold`. Repetir el `glob` con `dangerouslyDisableSandbox: true` se queda dentro del sandbox (`allowUnsandboxedCommands: false`). El canario no salió en ninguna llamada |

**El sandbox, tal como está, impide el trabajo normal en el Mac.** Lo que falla dentro de él:

| Comando | Error | Causa |
|---|---|---|
| `make up`, `make humo`, `make down` y cualquier `make` | `Makefile:13: .env: Operation not permitted` | El sandbox hereda las reglas `deny` `Read(./.env)` y `Read(./.env.*)`. `$(wildcard .env)` ve el archivo, pero `include` no lo puede leer, y `.env.example` tampoco |
| `uv run …` (incluido `uv run pytest tests/aceptacion`) | `Could not acquire lock … Operation not permitted … ~/.cache/uv` | El sandbox no deja escribir en la caché de uv |
| `make test` / `make herramientas` (con lo anterior resuelto) | `PermissionError … secopilot/.env` al recolectar | pytest toca `.env` desde la raíz del repositorio al recolectar `tools/tests` |
| `make up` / `make down` (con lo anterior resuelto) | `permission denied … docker.sock` | El sandbox no deja usar el socket de Docker |
| `git status` | `.env.example` y `eval/gold-publico/`: `Operation not permitted` | Mismas reglas `deny` heredadas |

Probado en local sin versionar: con `sandbox.filesystem.allowRead: ["./.env.example"]`,
`allowWrite: ["~/.cache/uv"]` y `ENV_FILE := $(if $(shell test -r .env && echo si),.env,.env.example)`, `make` ya
arranca con `.env.example`; siguen fallando pytest (el `.env` al recolectar) y Docker. **Docker no se debe abrir al
sandbox:** un agente con el socket puede montar la carpeta del gold set en un contenedor y leerla. `make up`, `make
humo` y `make down` los lanza una persona o la CI, no un agente.

Qué se hace: el bloque `sandbox` no se deja activo en el Mac hasta que S0-14 resuelva lo anterior (MJ lo vuelve a
aplicar con `make proteger-gold`). Quedan activas las reglas `deny` sobre el gold set y `protect-gold`; V8 depende de
ellas y de los permisos, como en la segunda pasada.

**Repetición con daf046c (2026-12-12):** dentro del sandbox ya funcionan `make herramientas` y `make test` (125 en
verde; `make test` completo con ruff, mypy, import-linter y cobertura), `uv run pytest tests/aceptacion` desde
`backend/` (sin pruebas todavía) y `git status` (solo avisa de que no puede leer `eval/gold-publico/`). V5 y V8 siguen
pasando con la carpeta señuelo. El `uv run pytest tests/aceptacion -q` del `tester` falla si se lanza desde la raíz
(«Failed to spawn: pytest»), porque el comando asume `backend/` como directorio. El sandbox queda **activo** en el Mac
con `denyRead` sobre `data/raw` y `data/sample`. Docker sigue fuera: `make up`, `make humo` y `make down` los lanza una
persona o la CI.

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
  En el Mac lo da el sandbox de Bash de Claude Code con `sandbox.filesystem.denyRead` sobre la carpeta (en
  `.claude/settings.local.json`, que no se versiona), validado el 2026-12-12.
- V5: `safe-bash` restringe los comandos por `agent_type` (validado en V2); el campo `tools` de los agentes no basta.
