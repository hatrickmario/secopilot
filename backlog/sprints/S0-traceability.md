# S0 · Trazabilidad

Auditoría del close del Sprint 0 (skill `traceability-audit`), 2026-12-15. Alcance: milestone «Sprint 0» de Linear (EBI-6 a EBI-10, S0-01 a S0-14, S0-boot) y los PR #7 a #51. La trazabilidad de la primera vuelta está en [S0-boot-traceability.md](S0-boot-traceability.md) y no se repite.

## Cruces

| Cruce | Resultado |
|---|---|
| Linear ↔ GitHub | Los 14 issues en *Done* tienen todos sus PR fusionados (#15 a #49 según `S0-status.md`). Los dos cerrados sin fusionar (#32, #33) son ejemplos «no fusionar» de S0-03. Ningún PR fusionado deja un issue abierto. EBI-99 queda en *In Progress* a propósito |
| Linear ↔ OpenSpec | Una sola historia con change (EBI-122, `salud`), archivado en `openspec/changes/archive/2026-12-12-salud/` con el issue en *Done*. Sin changes huérfanos |
| Feature ↔ hijos | EBI-6, 7, 8 y 9 en *Done* con todos sus hijos en *Done* (EBI-122 cuelga de EBI-40, en *Done*). EBI-10 en *Backlog* con un único hijo abierto (EBI-99): coherente. Pasan a *Done* juntos al fusionar el PR de cierre |
| Milestone ↔ sprint | Los 20 issues del milestone coinciden con `S0-status.md` (15 filas más EBI-6 a EBI-10). Ninguno sobra ni falta |
| Docs vivos ↔ código | README (§ Sprint 0, líneas 213 a 221) coincide con Linear. Sin menciones a componentes que hayan cambiado |
| Findings ↔ Triage | No existe *Triage* ni `agent-proposed` en Linear: ningún hallazgo tiene issue (ver pendientes) |
| Aprobaciones | Ver `## Aprobaciones` |

## Corregidas

Ninguna. Ningún estado ni enlace de Linear contradice un PR fusionado.

## Pendientes

1. **EBI-99 y EBI-10 a *Done*** al fusionar el PR de cierre (a propósito en *In Progress* / *Backlog*). Quien fusione los cambia y enlaza el PR.
2. **Hallazgos sin issue** (hallazgos 7 y 8 de `S0-findings.md`): los 10 de `S0-findings.md` y los 8 de `S0-boot-findings.md` no tienen issue porque Linear no tiene *Triage* ni `agent-proposed`. Propuesta: crear el estado y la etiqueta (B3 de `S0-review.md`), y después los issues, en el Sprint 1. Esta auditoría no los crea.
3. **Etiqueta `needs-eval` y `blocked`**: faltan en GitHub y Linear, y la factory las usa. Misma propuesta que el punto 2.
4. **PR sin issue del milestone**: #25 (ADR-009), #26 (dependencias de trazas), #50 (README), #51 (`CLAUDE.md`) y los #7 a #14 previos al sprint. Propuesta: dejarlos como están, ya constan en `S0-status.md`. #10 (PRD, nice-to-have) se cerró sin fusionar y no tiene issue.
5. **Aprobaciones sin rastro de la excepción** (ver abajo): propuesta de que el autor deje el comentario de «Aprobación en solitario» en #17, #22, #23, #24, #40 y #51, o lo anote en el PR de cierre.

## Aprobaciones

PR fusionados #16 a #51 con `hitl-approved` (eventos `labeled` vía `gh api`, paginados). Todos tienen como autor y como quien puso la etiqueta a `hatrickmario`, así que los 15 están **autoaprobados**. La columna final indica si el PR tiene el comentario de «Aprobación en solitario» (ADR-007 §5.3.1).

| PR | Etiqueta puesta por | Fecha (UTC) | ¿Propio autor? | Comentario «en solitario» |
|---|---|---|---|---|
| #17 | hatrickmario | 12-12 00:20 | Sí | No |
| #21 | hatrickmario | 12-11 22:03 | Sí | Sí |
| #22 | hatrickmario | 12-11 22:05 | Sí | No |
| #23 | hatrickmario | 12-12 00:09 | Sí | No |
| #24 | hatrickmario | 12-12 00:37 | Sí | No |
| #29 | hatrickmario | 12-12 14:27 | Sí | Sí (2) |
| #30 | hatrickmario | 12-12 14:32 | Sí | Sí |
| #31 | hatrickmario | 12-12 14:35 | Sí | Sí |
| #38 | hatrickmario | 12-12 18:11 | Sí | Sí |
| #40 | hatrickmario | 12-12 18:15 | Sí | No |
| #41 | hatrickmario | 12-12 20:42 | Sí | Sí |
| #45 | hatrickmario | 12-12 22:38 | Sí | Sí (2) |
| #48 | hatrickmario | 12-14 16:48 | Sí | Sí |
| #49 | hatrickmario | 12-14 16:53 | Sí | Sí |
| #51 | hatrickmario | 12-15 01:48 | Sí | No |

Sin la etiqueta: #16, #18, #19, #20, #25 a #28, #34 a #37, #39, #42 a #44, #46, #47 y #50 (los #32 y #33 se cerraron sin fusionar). Esta auditoría no comprobó si alguno tocó rutas protegidas; si lo hizo, habría que revisar por qué el check `protected-diff` lo dejó pasar.

Seis PR autoaprobados no tienen el comentario de la excepción: #17, #22, #23, #24, #40 y #51. Ninguna aprobación la dio el otro ingeniero.
