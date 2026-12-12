# S0-boot · Trazabilidad

Auditoría del close abreviado de `S0-boot` (ADR-007 §7.3, pasos 8 a 10; skill `traceability-audit`). La hizo Claude a mano, a petición de MJ,
porque la skill `sprint-close` solo la lanza una persona. Fecha: 2026-12-12.

Alcance: la historia EBI-122 (change `salud`), su PR de planning (#31), su PR de historia (#37) y los PR de la factory que la
habilitaron (#29, #30) o la documentan (#34, #35, #36, #38, #39).

## Cruces

| Cruce | Resultado |
|---|---|
| Linear ↔ GitHub | EBI-122 en *Done* con #37 fusionado (15:18 UTC). EBI-106 (S0-14) en *Done* con #29 y #30 fusionados. EBI-93 (S0-09) en *Done* con #36 fusionado |
| Linear ↔ OpenSpec | EBI-122 ↔ change `salud`, archivado en este PR como `openspec/changes/archive/2026-12-12-salud/`. Sin changes huérfanos: `openspec/changes/` queda vacío |
| Escenario ↔ prueba | Los 3 escenarios de `salud` tienen su prueba con `@pytest.mark.scenario` en `backend/tests/aceptacion/test_salud.py`; `trace` en verde en #37 |
| Milestone ↔ sprint | `S0-boot` tiene una sola historia (EBI-122). No hay `S0-boot-status.md`: en el plan B con un solo lote, el run se lanzó con `claude -p --agent` y el estado quedó en #37 |
| Docs vivos ↔ código | `backend/openapi.json` coincide con lo generado (G4 en verde). El README de `backend/src/secopilot/api/` ya describe el módulo. Ningún ADR menciona un componente que haya cambiado |
| Findings ↔ Triage | `S0-boot-findings.md` recoge los 8 hallazgos no bloqueantes de Gate 2. Todavía no tienen issue `agent-proposed`: se proponen en este PR. Los hallazgos del run están en `S0-boot-report.md`, y #38 corrige tres de ellos |

## Corregidas

- EBI-122 pasó de *In Progress* a *Done* al fusionarse #37.
- `tasks.md` del change `salud`: las tareas 1.1 a 1.4 quedan marcadas en el archivo. El dev no pudo marcarlas porque `enforce-contact-set`
  se lo impedía (lo corrige #38).
- `openspec/specs/salud/spec.md`: el *Purpose* que deja `openspec archive` («TBD») se sustituye por el propósito real.

## Pendientes

1. **Gate 2 de #37.** Se corrió a posteriori, a petición de MJ: `test-reviewer` aprobado, `design-principles-reviewer` aprobado y
   `/code-review` (effort low) sin hallazgos. Hay 8 hallazgos no bloqueantes en `S0-boot-findings.md`. Queda como desviación del arranque:
   Gate 2 debe correr antes del merge, no después.
2. **G6.** `make up`, `make humo` y `make down` pasaron en el Mac sobre master b8f2402 (5 de 5 comprobaciones, unos 10 s). La sesión de
   Remote Control no carga la configuración del proyecto, así que el sandbox no intervino.
3. **Filtro de avisos duplicado.** Las cuatro copias del filtro de `opentelemetry._logs` en las pruebas de #37 sobran cuando se fusione #38.
   Propuesta: quitarlas en la primera historia del Sprint 1 que toque esas pruebas.
4. **Horas-persona** de MJ para la tabla del informe (#39).
5. **Agentes en Remote Control.** No cargaban y se lanzaron con `claude -p --agent`. No depende del repositorio; queda en el informe.

## Aprobaciones

Todos los PR los abrió y los fusionó la cuenta `hatrickmario`. Claude trabaja con esa misma cuenta, así que toda aprobación es «del propio autor».

| PR | Rutas protegidas | `hitl-approved` | Aprobación en solitario (§5.3.1) |
|---|---|---|---|
| #29 | Sí | Puesta por el propio autor | [Comentario de MJ](https://github.com/hatrickmario/secopilot/pull/29#issuecomment-7653315593) |
| #30 | Sí | Puesta por el propio autor | [Comentario de MJ](https://github.com/hatrickmario/secopilot/pull/30#issuecomment-7653340451) |
| #31 | Sí | Puesta por el propio autor | [Comentario de MJ](https://github.com/hatrickmario/secopilot/pull/31#issuecomment-7653396810) |
| #34, #35, #36, #37 | No | No hace falta | — |

Las tres aprobaciones en solitario tienen el mismo motivo: «Se confirma en el cierre del sprint por el equipo». Este PR de cierre es ese
momento: el otro ingeniero debería revisar #29, #30 y #31 al aprobarlo.
