---
name: sprint-run
description: Lanza la implementación del sprint indicado según el plan de lotes aprobado. Solo la invoca un humano.
disable-model-invocation: true
argument-hint: "<n>"
---
<!-- ADR-007 §7.2 y Anexo C. Usa una sesión NUEVA, no la del planning (§10.4). -->
1. Comprueba que el plan de lotes `backlog/sprints/S$ARGUMENTS-plan.md` y los changes del sprint están en
   `master` (PR de planning fusionado con `hitl-approved`). Si no, detente y dilo.
2. Lee `backlog/sprints/current` y `backlog/sprints/S$ARGUMENTS-status.md` en el `master` más reciente
   (`git switch master && git pull`). `current` debe decir `$ARGUMENTS`; si no, o si falta el status, lo arreglas
   en el primer PR de estado (paso 4). Si el status ya tiene historias en curso, el run se reanuda desde ahí.
3. Según `orchestration_mode` de `.factory/profile.yaml`:
   - **B)** (el modo en uso desde ADR-007 v1.7) Orquesta tú: crea o reconstruye el status y un worktree por lote
     (`.worktrees/lote-<k>`), y aplica la skill `implement-story` a cada historia, en orden dentro de su lote, con
     hasta `max_parallel_devs` lotes a la vez. Cada historia lleva un agente `dev` nuevo con el resumen del lote.
   - **A)** Solo si una versión futura de Claude Code deja a un subagente lanzar subagentes (V1). Lanza el agente
     `sprint-orchestrator` con el número de sprint y la ruta del plan; él crea o reconstruye
     `S$ARGUMENTS-status.md`. Si ya no existe, lanza uno nuevo que reconstruya el status desde el plan, Linear y
     GitHub. Sigue las reglas del agente `sprint-orchestrator` (`.claude/agents/sprint-orchestrator.md`):
     no modificas el plan, contexto corto, reintentos de §10.3 y nada de rutas protegidas.
4. **Estado del sprint en `master`** (ADR-007 §8.3, v1.8). El otro ingeniero solo ve lo que está en `master`, así
   que el status no se queda en tu checkout. Publica `current`, `S$ARGUMENTS-status.md`, `-findings.md` y
   `-lessons.md` con un **PR de estado**:
   - **Cuándo:** al arrancar, cuando una historia cambia de estado (PR abierto, fusionado, `blocked`,
     `awaiting-human`), cuando un ingeniero decide algo que afecta al sprint y siempre antes de terminar la sesión.
     Puedes juntar varias actualizaciones de la sesión en un PR.
   - **Cómo:** rama `factory/estado-s$ARGUMENTS-<desc>` desde `origin/master`, solo archivos de `backlog/sprints/`,
     commit `docs(S$ARGUMENTS): estado del run …` con `Linear: <issue «Ciclo del sprint» del milestone>` y
     `Role: main`. Sin rutas protegidas, así que no lleva `hitl-approved`: lo fusionas tú con la CI en verde. Si
     `master` cambió, integra con `git merge origin/master` y conserva lo que escribió el otro ingeniero.
   - **Qué:** la cabecera (`Actualizado: <fecha>, por <ingeniero>` y `Próxima acción`), la tabla de historias, lo que
     necesita a una persona, las decisiones de los ingenieros y lo pendiente para el close.
   Los PR de historia no tocan estos archivos.
5. Cuando todos los lotes terminen (historias `merged` o `blocked`), publica el status final, resume el estado y
   propone `/sprint-close $ARGUMENTS`.
