# S0 · Lecciones y retro del proceso

Paso 6 de `/sprint-close` (ADR-007 §7.3). Cada lección lleva el cambio propuesto y cómo se comprueba en el Sprint 1. Las lecciones de la primera vuelta de la factory (V1 a V10 y el run de `S0-boot`) ya están en `S0-boot-report.md` y se aplicaron en #29, #30 y #38.

| # | Lección | Cambio | Dónde | Cómo se comprueba en el Sprint 1 |
|---|---|---|---|---|
| L1 | Una Feature no pasa a *Done* sola: hay que mirarla | Activar «Parent auto-close» en Linear (Settings > Team > Workflow), que solo puede hacer un ingeniero. Además, la auditoría de trazabilidad comprueba el cruce «Feature ↔ hijos» | Linear; `.claude/skills/traceability-audit/SKILL.md` (en este PR) | En el close del Sprint 1, ninguna Feature con todos sus hijos en *Done* sigue abierta, y `S1-traceability.md` trae el cruce |
| L2 | Un cuerpo de PR puede decir «Ninguna ruta protegida» cuando sí toca una (pasó en #45 con `eval/**`) | Antes de escribir la sección «Rutas protegidas», comparar el diff con `protected_paths` de `.factory/profile.yaml`. `CLAUDE.md` ya lista las rutas (#51) | Práctica de la sesión principal | `protected-diff` y la sección del cuerpo coinciden en todos los PR del Sprint 1 |
| L3 | Las horas reconstruidas a posteriori son estimaciones | Al pasar un issue a *Done*, quien lo cierra deja en un comentario las horas humanas que le dedicó. El close suma esos comentarios | `docs/proceso/dor-dod.md` ya pide las horas reales en el close; esto dice de dónde salen | `S1-report.md` trae las horas reales por issue sin reconstruirlas |
| L4 | Un spike de anotación no se puede «estimar» en lugar de ejecutarlo sin cambiar lo que depende de él | Cuando un issue se cierra con un criterio sustituido por una estimación o una decisión, el mismo PR revisa los issues que lo reciben («Recibe de sus bloqueantes») | Práctica del close y del planning | El planning del Sprint 1 revisa S1-14 con B1 |
| L6 | El flujo de licitaciones solo llega a un agente si su issue o su change lo citan, y 5 issues que lo implementan no lo hacen | `backlog-to-change` incluye en el change la sección del flujo que implementa la historia, si toca administración o empresa. El planning comprueba que el issue la cita | `.claude/skills/backlog-to-change/SKILL.md` (en este PR) | Los changes del Sprint 1 que tocan el flujo citan su sección |
| L5 | La factory pide estados y etiquetas que no se crearon | Crear *Triage*, `agent-proposed` y `blocked` en Linear, y `needs-eval` en GitHub (B3) | Configuración de Linear y GitHub | El primer hallazgo `agent-proposed` del Sprint 1 se crea en *Triage* |

## Especialización y revisores diferidos (paso 7)

Sin cambios. En el Sprint 0 solo hubo una historia (`S0-boot`), sin reintentos ni escalados y con Gate 2 a posteriori sin hallazgos bloqueantes. No hay datos para especializar agentes ni para activar revisores diferidos (ADR-007 §6.4 y §6.5). Se revisa en el close del Sprint 1.
