---
name: sprint-planning
description: Planning del sprint indicado con los ingenieros, hasta el PR de planning (HITL-1). Solo la invoca un humano.
disable-model-invocation: true
argument-hint: "<n>"
---
<!-- ADR-007 §7.1. Se ejecuta en el checkout principal, en una ventana de uso separada del run (§10.4). -->
Planning del sprint `S$ARGUMENTS`. Trabajas con el ingeniero, en el checkout principal, en la rama
`planning/S$ARGUMENTS` creada desde el `master` más reciente.

1. **Leer.** Milestone `S$ARGUMENTS` de Linear (Features, historias y comentarios, paginando hasta el final),
   PRD, ADRs, C4 y `backlog/sprints/S<n-1>-lessons.md`.
2. **Revisar cada historia** y anotar en `backlog/sprints/S$ARGUMENTS-plan.md`: ¿criterio de aceptación
   observable? ¿dependencias? ¿qué bounded contexts (perfil) y contratos toca? ¿toca `ai_sensitive_paths`?
3. **Eliminar ambigüedad** con el ingeniero, pregunta a pregunta, hasta que no quede nada que cambie el
   resultado (`grill-me`).
4. **Spike** si hay alta incertidumbre técnica: una sola pregunta, un criterio de salida y un límite de tiempo.
   Su código vive en `spikes/` y nunca se importa desde `backend/src/`.
5. **Diseño:** límites de módulos, contratos e interfaz pública de cada historia.
6. **Changes de OpenSpec:** una historia = un change, con la skill `backlog-to-change`. Valida con
   `npx --yes @fission-ai/openspec@2.3.0 validate --all --strict`.
7. **Lista de pruebas** por escenario dentro de `tasks.md`.
8. **Plan de lotes** en `S$ARGUMENTS-plan.md`: agrupa por dependencias, archivos, contratos, migraciones, rutas
   de IA y `uv.lock` compartidos (§8.2); ordena cada lote; declara las dependencias entre lotes que no se puedan
   evitar. Asigna `max_parallel_devs` como máximo de lotes en paralelo.
9. **DoR** de cada issue (los 9 puntos de ADR-007 §7.1; el punto 7, estimación en puntos Fibonacci, en
   `docs/proceso/dor-dod.md`), incluida la **lectura en frío**: lanza un subagente
   nuevo, sin este contexto, que lea el issue y su change y devuelva sus preguntas. Escribe las respuestas en el
   issue (como comentario) y el resultado por issue en el plan. Ningún issue sin DoR entra al run.
10. **Estado inicial** (ADR-007 §8.3, v1.8): escribe `$ARGUMENTS` en `backlog/sprints/current` y crea
    `backlog/sprints/S$ARGUMENTS-status.md` con la cabecera (objetivo, fechas, `Actualizado: <fecha>, por
    <ingeniero>`, `Próxima acción: HITL-1 del PR de planning`) y la tabla de historias del plan de lotes, todas en
    `todo`. Así, en cuanto se fusiona el planning, cualquiera de los dos ingenieros ve en qué punto está el sprint.
11. **HITL-1:** commit con `Linear:` de cada issue, push de `planning/S$ARGUMENTS` y PR. Dile al ingeniero que el
    **otro** ingeniero lo revisa, pone `hitl-approved` y lo fusiona. Tú nunca pones la etiqueta.
