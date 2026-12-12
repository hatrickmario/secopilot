# Definición de listo (DoR) y de hecho (DoD)

| Versión | Fecha | Cambio |
|---|---|---|
| 1 | 2026-12-12 | Aprobada por MJ (S0-10): estimación en puntos Fibonacci para historias y talla de camiseta para Features; DoD por tipo de trabajo |

Cada close puede cambiarla; el cambio sube la versión.

La DoR completa está en ADR-007 §7.1 (9 puntos) y la comprueba el planning (`sprint-planning`, paso 9). La DoD de una
historia de código es la de ADR-007 §9.3. Este documento concreta el punto 7 de la DoR y define la DoD de los demás
tipos de trabajo y del sprint, con la forma de comprobar cada punto.

## DoR, punto 7: estimación relativa en puntos Fibonacci

No se estima en tiempo: condiciona el trabajo y reduce la creatividad. Cada historia se estima en **puntos** de la
serie de Fibonacci, que integran complejidad, esfuerzo e incertidumbre en un solo número relativo.

| Puntos | Referencia inicial (se calibra) |
|---|---|
| **1** | Un cambio sin decisión de diseño. Ancla: `S0-boot`, `GET /api/v1/salud` (EBI-122) |
| **2** | Un endpoint o una regla con 1 a 3 escenarios, un solo bounded context y sin contrato nuevo |
| **3** | Varios escenarios, o un cambio de contrato con su `openapi.json` |
| **5** | Dos bounded contexts, o una migración, o una historia de IA con grabaciones existentes |
| **8** | Una historia de IA con grabaciones nuevas, o un lector o pipeline completo. Es el máximo que entra en un lote |
| **13** | No entra al run: se divide en el planning |

- **Quién estima.** Al principio, el agente del planning propone los puntos de cada historia con su razón, comparándola
  con las historias de referencia, y el ingeniero los confirma o los cambia en el paso 9. El valor queda en el campo
  *Estimate* de Linear.
- **Memoria de la serie.** Cada valor acumula los anteriores (5 = 2 + 3, 8 = 3 + 5): si una historia parece más que
  un 5 y menos que un 8, es un 8. La serie deja ver la incertidumbre en vez de esconderla en un decimal.
- **Ventana de 5 h (ADR-007 §10.4, regla 4).** Una historia de **13** se divide antes de entrar en un lote. Es la
  forma de cumplir el «menos de un tercio de la ventana» de §7.1 mientras no haya datos: V10 mostró que nadie ve el
  uso de la ventana durante el run, así que el límite se pone antes, en el planning.
- **Calibración en los Sprints 1 y 2.** En cada close se anotan, por historia, los puntos estimados, si la ventana la
  cortó y las horas humanas reales (revisión, HITL y anotación). Con eso se fija una **historia de referencia por
  valor** (1, 2, 3, 5 y 8), que sustituye a la columna de arriba. En el close del Sprint 2 se revisan la tabla y el
  límite de 13. Hasta entonces los puntos son provisionales, y el plan lo dice.
- **Capacidad.** El plan sigue teniendo 125 horas humanas (100 firmes y 25 variables). No se estiman por issue: se
  miden en cada close (`S<n>-report.md`). La velocidad en puntos por sprint se usa a partir del Sprint 3, cuando
  esté calibrada.

### Features: talla de camiseta

Los issues padre (Features) se estiman con **talla de camiseta**: XS, S, M, L o XL. Sirve para ordenar y repartir
el backlog entre sprints, no para el run. Tras la calibración, cada talla tendrá un rango de puntos (la suma de sus
historias); hasta entonces es una estimación relativa entre Features. Linear admite un solo tipo de estimación por
equipo, así que el campo *Estimate* queda en Fibonacci y la talla de cada Feature va en una etiqueta `talla:XS` a
`talla:XL`.

**Alternativas descartadas**

| Alternativa | Por qué |
|---|---|
| Horas humanas por issue y talla de ventana S, M o L | Estimar en tiempo condiciona y reduce la creatividad (decisión de MJ). Además eran dos escalas que no se convertían |
| Solo medir, sin estimar antes | La DoR existe para decidir antes de lanzar el lote, y V10 mostró que nadie ve el uso de la ventana durante el run |
| Talla de camiseta también para las historias | Es demasiado gruesa para decidir qué se divide antes del run |
| Puntos Fibonacci para las Features | Una Feature dura varios sprints; la precisión de los puntos no aporta nada al ordenar el backlog |

## DoD por tipo de trabajo

| Tipo | Hecho cuando | Cómo se comprueba |
|---|---|---|
| Historia de código | Escenarios en verde, G0 a G5 en verde, Gate 2 sin hallazgos bloqueantes, change de OpenSpec archivado e issue en *Done* | CI del PR (incluido `trace`), informe de `gate-review`, `openspec validate`, estado en Linear |
| Historia con IA | Lo anterior y evaluación local (HITL-4) sin regresión frente a `eval/linea-base.json` | Informe de `run-ai-eval` en el PR y check `ai-evidence` |
| Factory o documentación | PR fusionado por un ingeniero con los checks de la factory en verde y los documentos vivos actualizados | CI del PR (`pr-metadata`, `protected-diff`, `data-guard`) |
| Anotación del gold set | Pares anotados con estado esperado y documento que lo sustenta (PRD §7.1), revisados por el otro ingeniero o por la doble anotación del Sprint 7, y manifiesto con el SHA-256 de cada archivo | Manifiesto en `eval/corridas/` (sin texto de documentos, lo vigila `data-guard`); los anotadores dan por buena la revisión en el issue |
| Spike | Pregunta respondida con datos y decisión escrita en el ADR o en `docs/adr/decisiones-sprint-0.md` | Enlace al documento desde el issue |
| Decisión | Decisión escrita con sus alternativas descartadas en el ADR, el PRD o `decisiones-sprint-0.md`, y aprobada por un ingeniero | PR fusionado y enlazado desde el issue |
| Planning | PR de planning fusionado con `hitl-approved` (HITL-1) y DoR cumplida en cada issue que entra al run | `S<n>-plan.md` con el resultado de la DoR por issue |
| Close | PR de cierre fusionado con `hitl-approved`, changes archivados y lecciones convertidas en cambios de proceso | `S<n>-traceability.md`, `S<n>-report.md` y `openspec/changes/archive/` |
| Sprint | Close hecho: trazabilidad sin huecos, puntos estimados frente a lo ocurrido (historias cortadas por la ventana), horas humanas reales y línea base actualizada si cambió | `S<n>-traceability.md` y `S<n>-report.md` |

**Descartado:** una DoD única para todo. Obligaría a pedir una evaluación con el modelo a un PR de documentación, o a
dejarla opcional en las historias con IA.
