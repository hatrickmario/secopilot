# Factory de agentes (`.claude/`)

Agentes, skills y hooks de ADR-007 (§6.4, §10.2, §11.1 y Anexo A). Todo `.claude/` es ruta protegida (HITL-3):
lo cambia un ingeniero en un PR con `hitl-approved` puesta por el otro.

| Carpeta | Contenido |
|---|---|
| `agents/` | `sprint-orchestrator` (plan A), `dev`, `dev-escalated`, `tester`, `test-reviewer`, `design-principles-reviewer`, `traceability-auditor` |
| `skills/` | `sprint-planning`, `sprint-run`, `sprint-close` (solo humano), `backlog-to-change`, `implement-story`, `gate-review`, `sync-contracts`, `run-ai-eval`, `traceability-audit` |
| `hooks/` | `protect-paths`, `enforce-contact-set`, `safe-bash`, `protect-gold`, `protect-linear`, `wait-for-ci`, `inject-sprint-state` |
| `settings.json` | Allowlist y denylist de Bash, hooks y `CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH=3`. Sin `bypassPermissions` |

Los hooks solo usan la biblioteca estándar de `python3` y leen `.factory/profile.yaml`; sus pruebas están en
`tools/tests/test_hooks.py` (`make herramientas`).

## Puesta en marcha en cada máquina

1. Skills externas que usan los agentes (ADR-007 §11.2): instala los plugins `superpowers` y `mattpocock-skills`.
   Las skills de OpenSpec 2.3.0 (`/openspec-propose`, `apply`, `archive`…) aún no están en el repositorio:
   `npx --yes @fission-ai/openspec@2.3.0 init --tools claude --scope project` las genera en `.agents/skills/`
   (probado en un repositorio vacío). Se añaden en el primer PR de S0-boot, revisando lo que genera.
2. Gold set: pon la ruta absoluta de tu carpeta local en `SECOPILOT_GOLD_DIR` del `.env` y ejecuta
   `make proteger-gold`. Escribe en `.claude/settings.local.json` (no se versiona), sin borrar lo que ya tenga:

   ```json
   {
     "permissions": {
       "deny": [
         "Read(//ruta/absoluta/del/gold/**)", "Grep(//ruta/absoluta/del/gold/**)",
         "Glob(//ruta/absoluta/del/gold/**)", "Edit(//ruta/absoluta/del/gold/**)",
         "Write(//ruta/absoluta/del/gold/**)"
       ]
     },
     "sandbox": {
       "enabled": true,
       "failIfUnavailable": true,
       "allowUnsandboxedCommands": false,
       "filesystem": {
         "denyRead": ["/ruta/absoluta/del/gold"],
         "allowRead": ["./.env.example"],
         "allowWrite": ["~/.cache/uv"]
       }
     }
   }
   ```

   Reinicia Claude Code y comprueba con `/sandbox` que está activo. Por qué cada parte (V8 de S0-boot):
   - Las reglas `deny` cubren Read, Grep, Glob, Edit y Write, que corren **fuera** del sandbox. `//` al principio
     indica una ruta absoluta.
   - El sandbox cubre Bash y lo que lance, también en los subagentes: `cat $(ls -d …)`, `find -exec` o un `glob` de
     Python no llegan al hook, pero el sistema operativo les niega la lectura.
   - `failIfUnavailable`: si el sandbox no arranca, Claude Code no arranca (si no, los comandos correrían sin él).
   - `allowUnsandboxedCommands: false`: Claude no puede repetir un comando fallido fuera del sandbox.
   - El sandbox hereda las reglas `deny` de lectura. `allowRead` devuelve `.env.example`, y el `Makefile` usa
     `.env.example` cuando no puede leer `.env`: dentro del sandbox, los agentes nunca ven tus credenciales.
     `allowWrite` deja a `uv` usar su caché. `eval/gold-publico/` sigue sin listarse, también para `git status`.
   - **Docker queda fuera del sandbox a propósito:** con el socket, un agente podría montar el gold set en un
     contenedor y leerlo. `make up`, `make humo` y `make down` los lanzas tú (`!make up` o tu terminal) o la CI.

   El hook `protect-gold` sigue como primera línea: bloquea cualquier llamada que mencione la carpeta,
   `eval/gold-publico/`, los patrones de nombre del perfil o la variable `SECOPILOT_GOLD_DIR`. En Linux el sandbox
   necesita `bubblewrap` y `socat`.
3. Fija en `.factory/profile.yaml` (`versions.claude_code`) la versión de Claude Code que usen los dos ingenieros.

## Qué falta validar (ADR-007 §15.3, S0-boot)

Lo escrito aquí asume comportamientos de Claude Code que se comprueban en el sprint de arranque. Cada uno tiene su
alternativa en el ADR:

- **V2:** si la entrada de `PreToolUse` trae `agent_type`, `enforce-contact-set` restringe al tester y al dev; si
  no, esa regla queda solo en la CI (`protected-diff`).
- **V5 (resuelto en S0-14):** el campo `tools` de los agentes no restringe Bash. `safe-bash` lo hace cumplir con
  `agent_type`: un subagente con definición en `.claude/agents/` solo ejecuta comandos que empiecen por uno de sus
  prefijos `Bash(<prefijo>:*)`, cada comando de una cadena (`&&`, `;`, `|`, `&`) por separado, sin `$(…)`, comillas
  invertidas ni subshells, sin `..`, y lo que va detrás de `git -C .worktrees/<lote>` o de
  `uv run --directory .worktrees/<lote>` también debe estar en su lista. La sesión principal y los agentes que no son
  de la factory no cambian.
- **V6:** los permisos `Bash(git -C .worktrees/*)` y `Bash(uv run --directory .worktrees/*)` asumen que los
  agentes pasan la ruta del worktree a cada comando. Van sin `:`: `Bash(x/:*)` equivale a `Bash(x/ *)`, que exige
  un espacio tras la barra y no casaba con `.worktrees/lote-1` (visto en S0-boot).
- **V8 (resuelto en S0-14):** las reglas `deny` y el hook no bastan contra rutas construidas en Bash; la garantía es
  el sandbox de Bash que escribe `make proteger-gold` (punto 2 de arriba).
- `protect-linear` asume los nombres de herramientas del MCP de Linear (`save_issue`, `delete_*`). Si cambian, el
  matcher `mcp__.*[Ll]inear.*` sigue aplicando, pero las reglas por nombre hay que revisarlas.
