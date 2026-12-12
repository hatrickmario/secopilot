---
name: sprint-run
description: Lanza la implementación del sprint indicado según el plan de lotes aprobado. Solo la invoca un humano.
disable-model-invocation: true
argument-hint: "<n>"
---
<!-- ADR-007 §7.2 y Anexo C. Usa una sesión NUEVA, no la del planning (§10.4). -->
1. Comprueba que el plan de lotes `backlog/sprints/S$ARGUMENTS-plan.md` y los changes del sprint están en
   `master` (PR de planning fusionado con `hitl-approved`). Si no, detente y dilo.
2. Escribe `$ARGUMENTS` en `backlog/sprints/current`.
3. Según `orchestration_mode` de `.factory/profile.yaml`:
   - **B)** (el modo en uso desde ADR-007 v1.7) Orquesta tú: crea o reconstruye el status y un worktree por lote
     (`.worktrees/lote-<k>`), y aplica la skill `implement-story` a cada historia, en orden dentro de su lote, con
     hasta `max_parallel_devs` lotes a la vez. Cada historia lleva un agente `dev` nuevo con el resumen del lote.
   - **A)** Solo si una versión futura de Claude Code deja a un subagente lanzar subagentes (V1). Lanza el agente
     `sprint-orchestrator` con el número de sprint y la ruta del plan; él crea o reconstruye
     `S$ARGUMENTS-status.md`. Si ya no existe, lanza uno nuevo que reconstruya el status desde el plan, Linear y
     GitHub. Sigue las reglas del agente `sprint-orchestrator` (`.claude/agents/sprint-orchestrator.md`):
     no modificas el plan, contexto corto, reintentos de §10.3 y nada de rutas protegidas.
4. Cuando todos los lotes terminen (historias `merged` o `blocked`), resume el estado y propone
   `/sprint-close $ARGUMENTS`.
