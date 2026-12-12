# S0-boot · Plan

Sprint de arranque de la factory (ADR-007 §15.1, paso 3). Una sola historia trivial que recorre planning, run,
compuertas, merge y close abreviado (pasos 8 a 10 de §7.3). Modo de orquestación: B (ADR-007 v1.7, §15.4).

## Historias

| Issue | Change | Bounded context | Contratos | IA | Depende de |
|---|---|---|---|---|---|
| [EBI-122](https://linear.app/ebis-lab/issue/EBI-122) · Responder `GET /api/v1/salud` | `salud` | `api` | `GET /api/v1/salud` | No | S0-03 (factory en `master`) |

## Lotes

| Lote | Historias, en orden | Worktree | Motivo |
|---|---|---|---|
| 1 | EBI-122 | `.worktrees/lote-1` | Única historia |

Paralelismo: 1 lote. Sin dependencias entre lotes.

## DoR (ADR-007 §7.1)

| # | Punto | EBI-122 |
|---|---|---|
| 1 | Feature padre y justificación | Sí: hija de S0-03 (EBI-40); la justifica el riesgo de S0-03 (factory sin probar) |
| 2 | Criterios observables y verificación | Sí: tres escenarios WHEN/THEN; se verifica con las pruebas de aceptación, `trace` y G4 |
| 3 | Dependencias cerradas | Depende de que la factory esté en `master` (#17 fusionado) y de los PR de S0-14 (#29 y #30) para correr con los controles de V5 y el plan B |
| 4 | Change validado con lista de pruebas | Sí: `openspec validate salud --strict` en verde; aprobación en este PR |
| 5 | Datos de prueba | No usa datos: ni documentos ni procesos reales |
| 6 | Spike | No hace falta |
| 7 | Tipo, estimación y qué deja | feature · S (muy por debajo de un tercio de la ventana) · deja la aplicación FastAPI, la salud y el primer `openapi.json`. La escala S/M/L de S0-10 sigue pendiente de la decisión 6 de MJ |
| 8 | Paralelismo | Sí: es la única historia |
| 9 | Lectura en frío | Hecha el 2026-12-12 con un subagente sin contexto: 8 preguntas, respondidas en `openspec/changes/salud/design.md` (sección Decisions) y en un comentario del issue |

## Cómo se ejecuta el run (plan B)

1. Con este PR fusionado (HITL-1), una sesión nueva ejecuta `/sprint-run S0-boot` en el Mac, con los hooks cargados
   y `make proteger-gold` aplicado.
2. `implement-story EBI-122 salud 1`: tester en rojo (`Role: tester`, `Red-Evidence:`), `dev` nuevo en verde,
   `make test`, push y PR, `gate-review`, merge.
3. Close abreviado: archivar el change, auditoría de trazabilidad y PR de cierre con `S0-boot-report.md`.

Se registran las horas-persona reales del planning, del run y del close para el informe (S0-03, S0-12).
