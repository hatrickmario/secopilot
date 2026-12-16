---
name: implement-story
description: Lleva UNA historia de un lote desde la rama hasta el merge (pasos 1 a 8 de ADR-007 §7.2). La usa el orquestador del run.
argument-hint: "<LINEAR-ID> <change-id> <lote>"
---
<!-- ADR-007 §7.2, §6.3 y §10.3. Worktree del lote: .worktrees/lote-<k>. -->
Historia `$ARGUMENTS`.

0. **Consultar el status.** Antes de nada, lee `backlog/sprints/S<n>-status.md` en `origin/master`
   (`git fetch origin master && git show origin/master:backlog/sprints/S<n>-status.md`; ADR-007 §8.3). Detente y
   avisa al ingeniero si la historia ya está `in-progress` (salvo que reanudes tu propio run), `in-review` o
   `merged`, si está `blocked` o `awaiting-human`, o si no le toca por el orden del lote. Anota las decisiones de los ingenieros, los pendientes y
   el resumen del lote que le afecten: se los pasas al `tester` (paso 2) y al `dev` (paso 3).
1. **Preparar.** `git -C .worktrees/lote-<k> fetch origin master` y crea la rama `<LINEAR-ID>/<change-id>` desde
   `origin/master`. Mueve el issue a *In Progress*. Fila en `S<n>-status.md`: `in-progress`, intento 1. Los cambios
   del status llegan a `master` en el PR de estado del run (ADR-007 §8.3), nunca en el PR de la historia.
2. **Rojo.** Lanza el agente `tester` con el worktree, el issue, el change y lo que anotaste en el paso 0. Comprueba en su mensaje final que al
   menos una prueba nueva falla por una aserción y que su commit lleva `Role: tester` y `Red-Evidence:`.
3. **Verde.** Lanza un agente `dev` **nuevo** para esta historia (V4: no se puede reanudar un worker). Pásale el
   worktree, el issue, el change, lo que anotaste en el paso 0 y el **resumen del lote** de `S<n>-status.md`: por cada historia anterior del
   lote, sus commits, las decisiones que tomó y los hallazgos que afectan a las siguientes. Al terminar la historia,
   añade la suya a ese resumen.
4. **Compuertas locales.** El worker termina con `make test` en verde y su bloque `## Resultado`. Si es
   `needs-recording`: historia `awaiting-human`, petición con `run-ai-eval`, y el lote espera.
5. **PR.** `git -C .worktrees/lote-<k> push -u origin <rama>` y `gh pr create` con el `Red-Evidence` en la
   descripción y, si la historia es de IA, la sección `## Evaluación local` que deja la persona. Registra los
   hallazgos y lecciones del worker en `S<n>-findings.md` y `S<n>-lessons.md` y crea los issues `agent-proposed`
   en *Triage*. Status: `in-review`.
6. **Compuertas.** Skill `gate-review` con el número del PR.
7. **Merge.** Con Gate 1 en verde y Gate 2 sin bloqueantes: si la rama no está al día, `gh pr update-branch` y
   repite Gate 1 (Gate 2 solo si cambió el Contact set). Después `gh pr merge --squash`, issue a *Done* con los
   enlaces al PR y al run de CI, status `merged`, y siguiente historia del lote. Si el PR toca rutas protegidas o
   `ai_sensitive_paths`, no lo fusionas: lo fusiona el aprobador.
8. **Si algo falla:** fallo en las pruebas → vuelve al `tester`; fallo en el código → un `dev` nuevo con el resumen del lote y el fallo. Cuenta el
   intento (§10.3): reintentos con effort high; el último, `dev-escalated` o el tester; agotados, `blocked` con un
   informe (qué se intentó, evidencia y una pregunta concreta). Nunca reintentes una prueba intermitente hasta que
   salga verde: cuenta como fallo.
