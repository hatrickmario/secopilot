# S1 · Informe del sprint

Close del Sprint 1 (S1-15, [EBI-115](https://linear.app/ebis-lab/issue/EBI-115)), 18-dic. El sprint fue del 14 al
18-dic. Detalle en `S1-status.md`, `S1-review.md`, `S1-findings.md`, `S1-lessons.md` y `S1-traceability.md`.

## Resultado

- **Objetivo del milestone: se cumple.** El flujo completo corre en G3, en el navegador (`make e2e-navegador`, 2 de 2
  en el Mac de MJ) y con un pliego real de 68 páginas: 96,7 % de citas verificadas y 80 % de requisitos correctos en la muestra humana.
- **Issues:** 21 historias en *Done*: las 18 del plan y 3 que se añadieron durante el sprint (EBI-138, EBI-143 y
  EBI-137). S1-15 pasa a *Done* con este PR.
- **OpenSpec:** 17 de 18 changes archivados.

## Puntos

| Concepto | Puntos |
|---|---|
| Plan (18 historias, tras dividir las de 13) | 123 |
| Añadidos en el sprint (EBI-138: 2, EBI-143: 1, EBI-137: 1) | 4 |
| Entregados | **127** (103 % del plan) |

Ninguna historia se quedó fuera. Es la primera calibración de los puntos Fibonacci (`dor-dod.md`); la segunda es el
close de S2.

## Horas humanas

Horas-persona sumadas de los dos ingenieros (planning, aprobaciones, grabaciones, evaluación local, revisión y trabajo
manual). Las estimadas son la suma de las seis Features del milestone en Linear.

| Concepto | Estimadas | Reales |
|---|---|---|
| Sprint 1 completo | 9 (EBI-11: 1, EBI-12: 2, EBI-13: 1,5, EBI-14: 2, EBI-15: 2, EBI-16: 0,5) | **15** (MJ, 18-dic) |

Desviación: +6 h (+67 %). Supera el 30 % del criterio de EBI-115, así que **los sprints 2 a 8 se replanifican antes de
abrir el planning de S2**, y lo que no quepa sale de la línea de corte con la aprobación del autor. Con S0 (19 h frente a
18) el acumulado es 34 h reales frente a 27 estimadas (+26 %). Las historias añadidas durante el sprint (EBI-137,
EBI-138 y EBI-143) no tenían horas estimadas.

## Métricas del proceso (ADR-007 §13)

| Métrica | Valor |
|---|---|
| Objetivo del milestone | Alcanzado |
| PR de historia | 22 para 21 historias (S1-05 tuvo dos: #66 y #79), todos fusionados (#54 a #59, #66, #67, #69 a #74, #76, #79, #85, #94 a #96, #106, #107) |
| Paradas del run | 1: lote 1 en S1-04 por una ruta protegida (`tools/humo.py`, arreglada en #60) |
| Hallazgos de Gate 2 | 39 en `S1-findings.md`; los bloqueantes se corrigieron en el mismo PR (#69, #71, #79, #95) |
| Fallos intermitentes | 1 (interbloqueo en G2, dos veces), arreglado en #106 |
| Aprobaciones de rutas protegidas | 22 PR con `hitl-approved`: 18 en solitario por su autor y 4 por el otro ingeniero (`S1-traceability.md`) |
| Discrepancias de trazabilidad | 10, ninguna bloqueante (`S1-traceability.md`) |
| Coste en tokens por historia y por agente | No medido |
| Coste del modelo en `make eval` | No medido: faltan los precios de Haiku 5.5 en `prompts/precios.yaml` (HITL-4), EBI-151 |
| Hallazgos fuera de alcance registrados frente a implementados | 39 registrados; 4 implementados en el sprint (EBI-137, EBI-138, EBI-143 y #79) |

## Línea base de la evaluación

Sin cambios en `eval/linea-base.json`: la evaluación `dev` no se midió porque aún no hay gold anotado (S2-11). La corrida del 16-dic sobre el
pliego de la demo es la referencia para medir el prompt v2 (EBI-136).
