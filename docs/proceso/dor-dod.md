# Definición de listo (DoR) y de hecho (DoD)

> **Borrador (S0-10).** Falta la decisión 6 de MJ: aprobar las dos escalas del punto 7 de la DoR y su revisión en
> el close del Sprint 1. Hasta entonces manda ADR-007 §7.1.

La DoR completa está en ADR-007 §7.1 (9 puntos) y la comprueba el planning (`sprint-planning`, paso 9). Este documento
concreta el punto 7 y define la DoD por tipo de trabajo, con la forma de comprobar cada punto.

## DoR, punto 7: dos estimaciones separadas

Cada historia lleva dos estimaciones, que no se convierten la una en la otra:

| Estimación | Qué mide | Para qué sirve |
|---|---|---|
| **Horas humanas** | Tiempo de los ingenieros: revisión, HITL y anotación | Se descuentan de la capacidad del proyecto (125 h: 100 firmes y 25 variables) |
| **Tamaño de ventana: S, M o L** | Contexto que consume el worker en la ventana de 5 h | Una historia **L** (más de un tercio de la ventana, ADR-007 §10.4) se divide en el planning, antes de entrar en un lote |

Referencias iniciales para la talla, que se calibran con S0-boot y el Sprint 1:

- **S:** un endpoint o una regla, con 1 a 3 escenarios y un solo bounded context.
- **M:** varios escenarios o dos bounded contexts, o un cambio de contrato con su `openapi.json`.
- **L:** más que eso, o una historia de IA que necesita grabaciones nuevas.

Las dos escalas se revisan en el close del Sprint 1, con las horas reales y las historias cortadas por la ventana
(métricas de ADR-007 §13). Hasta entonces la talla es una estimación, y el plan lo dice.

**Alternativas descartadas**

| Alternativa | Por qué |
|---|---|
| Convertir horas en fracción de ventana | No hay relación estable: una historia corta de revisar puede llenar la ventana, y al revés. Mezclarlas esconde el riesgo que la DoR quiere ver |
| Solo medir, sin estimar antes | La DoR existe para decidir antes de lanzar el lote. Además V10 falló: nadie ve el uso de la ventana durante el run, así que la estimación previa es la única defensa |
| Puntos de historia | Nadie más usa esa escala, y la capacidad del plan ya está en horas |

## DoD por tipo de trabajo

| Tipo | Hecho cuando | Cómo se comprueba |
|---|---|---|
| Historia de código | Escenarios en verde, G0 a G5 en verde, Gate 2 sin hallazgos bloqueantes, change de OpenSpec archivado e issue en *Done* | CI del PR (incluido `trace`), informe de `gate-review`, `openspec validate`, estado en Linear |
| Historia con IA | Lo anterior y evaluación local (HITL-4) sin regresión frente a `eval/linea-base.json` | Informe de `run-ai-eval` en el PR y check `ai-evidence` |
| Factory, documentación o planning | PR fusionado por un ingeniero con los checks de la factory en verde y los documentos vivos actualizados | CI del PR (`pr-metadata`, `protected-diff`, `data-guard`) |
| Spike | Pregunta respondida con datos y decisión escrita en el ADR o en `docs/adr/decisiones-sprint-0.md` | Enlace al documento desde el issue |
| Sprint | Close hecho: trazabilidad sin huecos, horas reales frente a estimadas y línea base actualizada si cambió | `S<n>-traceability.md` y `S<n>-report.md` |

**Descartado:** una DoD única para todo. Obligaría a pedir una evaluación con el modelo a un PR de documentación, o a
dejarla opcional en las historias con IA.
