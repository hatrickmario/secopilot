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
2. Gold set: pon la ruta de tu carpeta local en `SECOPILOT_GOLD_DIR` del `.env` y crea
   `.claude/settings.local.json` (no se versiona) con las reglas `deny` sobre esa carpeta:

   ```json
   {
     "permissions": {
       "deny": [
         "Read(//ruta/absoluta/del/gold/**)",
         "Grep(//ruta/absoluta/del/gold/**)",
         "Glob(//ruta/absoluta/del/gold/**)",
         "Edit(//ruta/absoluta/del/gold/**)",
         "Write(//ruta/absoluta/del/gold/**)",
         "Bash(*gold*)"
       ]
     }
   }
   ```

   `//` al principio indica una ruta absoluta en las reglas de permisos de Claude Code. El hook `protect-gold`
   bloquea además cualquier llamada que mencione la carpeta, `eval/gold-publico/`, los patrones de nombre del
   perfil o la variable `SECOPILOT_GOLD_DIR`.
3. Fija en `.factory/profile.yaml` (`versions.claude_code`) la versión de Claude Code que usen los dos ingenieros.

## Qué falta validar (ADR-007 §15.3, S0-boot)

Lo escrito aquí asume comportamientos de Claude Code que se comprueban en el sprint de arranque. Cada uno tiene su
alternativa en el ADR:

- **V2:** si la entrada de `PreToolUse` trae `agent_type`, `enforce-contact-set` restringe al tester y al dev; si
  no, esa regla queda solo en la CI (`protected-diff`).
- **V5:** el campo `tools` de los agentes usa patrones `Bash(...:*)`. Si no se respetan, la restricción pasa a
  `safe-bash` por tipo de agente.
- **V6:** los permisos `Bash(git -C .worktrees/:*)` y `Bash(uv run --directory .worktrees/:*)` asumen que los
  agentes pasan la ruta del worktree a cada comando.
- **V8:** `protect-gold` y las reglas `deny` deben impedir leer el gold set por Read, Grep, Glob y Bash.
- `protect-linear` asume los nombres de herramientas del MCP de Linear (`save_issue`, `delete_*`). Si cambian, el
  matcher `mcp__.*[Ll]inear.*` sigue aplicando, pero las reglas por nombre hay que revisarlas.
