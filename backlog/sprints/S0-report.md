# S0 · Informe del sprint

Close del Sprint 0 (S0-12, [EBI-99](https://linear.app/ebis-lab/issue/EBI-99)), 2026-12-15. Detalle en `S0-status.md`, `S0-review.md`, `S0-findings.md`, `S0-lessons.md` y `S0-traceability.md`. La primera vuelta de la factory está en los archivos `S0-boot-*.md`.

## Resultado

- **Puerta de salida, nivel A: pasa.** Cinco puntos con evidencia y S0-06 por decisión del autor: las citas quedaron al 94,7 % por el lector de tablas, con precisión humana de 20/20.
- **Decisión: seguir** (MJ, 15-dic). El Sprint 1 arranca con el plan, a la espera de sus nuevas fechas (B4).
- **Nivel B:** dos puntos pendientes con dueño y fecha 16-dic: confirmar los minutos estimados del piloto y comprobar los procesos de telecomunicaciones (`S0-review.md` §1).
- **Issues:** 14 de 15 en *Done*. S0-12 pasa a *Done* con este PR.

## Horas humanas

En horas-persona sumadas de los dos ingenieros, incluidas las de los ADR y los PR 7, 8 y 9 (criterio de S0-12).

| Concepto | Estimadas | Reales |
|---|---|---|
| Sprint 0 completo: issues, ADR y PRD previos (#7 a #14) | 18 (solo los issues, `S0-status.md`) | **19** (MJ, 15-dic) |
| De ellas, `S0-boot` (planning, run y close abreviado) | — | 11, estimación a posteriori (`S0-boot-report.md`) |

Desviación: +1 h (+5,6 %) sobre lo estimado, y las 19 h ya incluyen los ADR y los PR 7, 8 y 9, que el plan no estimaba aparte. El plan propuesto queda en 106 h frente al tope de 105 h (plan de sprints §8): 1 h por encima. No se aplica ningún paso de la línea de corte en reserva sin la aprobación del autor; el siguiente sería R1 (2 h) o R6 (12,5 h). Se vuelve a medir en el close del Sprint 1.

Con las reales se recalcula la suma de los sprints siguientes frente al tope de 105 h (plan de sprints §8). Ningún paso de la línea de corte en reserva se aplica sin la aprobación del autor.

## Puntos

Los issues del Sprint 0 no tenían puntos: la estimación Fibonacci se adoptó el 14-dic (S0-10, #41). La comparación de puntos estimados frente a lo ocurrido empieza en el Sprint 1.

## Métricas del proceso (ADR-007 §13)

Solo una historia pasó por la factory (`S0-boot`, #37), así que estas cifras describen el arranque, no una tendencia.

| Métrica | Valor |
|---|---|
| Objetivo del milestone | Alcanzado: la puerta de salida pasa (un punto, por decisión del autor) |
| PRs de historia en verde al primer intento | 1 de 1 (#37) |
| Reintentos y escalados | 0 |
| Hallazgos bloqueantes de Gate 2 por revisor | 0. Gate 2 se corrió a posteriori: 8 no bloqueantes (3 de `test-reviewer` y 5 de `design-principles-reviewer`) |
| Discrepancias de trazabilidad por tipo | `S0-traceability.md` |
| Coste en tokens por historia y por agente | No medido |
| Historias fusionadas por ventana de 5 h | 1. El run duró unos 7 minutos de reloj |
| Tokens del orquestador por historia | No aplica: plan B, sin orquestador (ADR-007 §15.4) |
| Hallazgos fuera de alcance registrados frente a implementados | 8 registrados, 0 implementados |

## Línea base de la evaluación

Sin cambios: no hay gold set anotado ni código de IA. `eval/linea-base.json` sigue con los valores iniciales.
