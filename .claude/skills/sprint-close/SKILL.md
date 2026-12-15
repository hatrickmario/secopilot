---
name: sprint-close
description: Cierre del sprint indicado con los ingenieros, hasta el PR de cierre. Solo la invoca un humano.
disable-model-invocation: true
argument-hint: "<n>"
---
<!-- ADR-007 §7.3. Los pasos 5 a 8 solo se proponen: todo entra en el PR de cierre que aprueba el humano. -->
Cierre del sprint `S$ARGUMENTS`, en el checkout principal y en la rama `close/S$ARGUMENTS`.
Entrada: `S$ARGUMENTS-status.md`, `-findings.md` y `-lessons.md` del `master` más reciente (los publica el run,
ADR-007 §8.3) y la CI de `master`. Empieza por la sección «Pendiente para el close» del status.

1. **Review:** ¿se cumple el objetivo del milestone? Se demuestra con E2E y con el gold set completo, no contando
   issues. Pide a la persona la evaluación local con la partición `dev` (`run-ai-eval --split dev`); la partición
   `test` solo se usa en la ejecución final (ADR-007 v1.7, §7.3). Al repositorio solo llegan métricas agregadas.
2. **Feedback** del ingeniero sobre el incremento real → `S$ARGUMENTS-review.md`.
3. **Backlog:** propone issues nuevos o modificados, divisiones y replanificaciones, cada uno con su razón. Los
   ingenieros los aceptan sacándolos de *Triage* (HITL-2); tú no.
4. **Sprint siguiente:** detállalo con lo aprendido si estaba sin detallar (`grill-me`).
5. **Documentos vivos:** propone cambios a PRD, C4, README y ADRs (uno nuevo por decisión transversal).
6. **Retro del proceso:** convierte las lecciones en cambios de skills, agentes, hooks o modelos, cada uno con su
   forma de verificarlo en el sprint siguiente. Crea las skills candidatas aprobadas.
7. **Especialización y revisores diferidos** (ADR-007 §6.4 y §6.5) a la vista de las métricas de §13.
8. **Archivar en OpenSpec** los changes con código fusionado, escenarios en verde y sin excepciones abiertas
   (`/openspec-verify` → `/openspec-archive`).
9. **Trazabilidad:** lanza el agente `traceability-auditor` (skill `traceability-audit`).
10. **DoD del sprint** (`docs/proceso/dor-dod.md`): puntos estimados frente a lo ocurrido y horas humanas reales
    en el informe. Deja el status en su versión final: cabecera `Estado: cerrado`, `Actualizado: <fecha>, por
    <ingeniero>` y `Próxima acción: /sprint-planning <n+1>`, con cada pendiente resuelto o convertido en issue.
    **PR de cierre** con los archivos del sprint, los documentos vivos, el archivo de OpenSpec y los cambios de
    proceso. Lo revisa y fusiona el **otro** ingeniero con `hitl-approved`. Publica `S$ARGUMENTS-report.md` en
    el milestone de Linear, con las métricas de §13.
