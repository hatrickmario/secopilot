# Design: validar-requisitos

## Context

ADR-008 §3.7 (etapa `validacion`, fallo → `pendiente_revision`), PRD §3 paso 1 y D23. Diseño común en
`backlog/sprints/S1-plan.md` §4.

## Public interface

- `prompts/validacion/v1/sistema.md` y `esquema.json`: respuesta `{"respalda": bool, "motivo": str}`.
- `secopilot.dominio.revision.estado_tras_validacion(respuesta: RespuestaValidacion | None) ->
  (EstadoRevision, motivo)`: `validado_automaticamente` solo si `respalda` es `true`; en cualquier otro caso,
  incluido `None` por fallo, `pendiente_revision`.
- `Requisito` añade `motivo_revision: str | null` y `fragmento_citado: str`.
- `GET /api/v1/licitaciones/{licitacion_id}/requisitos?estado_revision=pendiente_revision` filtra.
- `GET /api/v1/licitaciones/{licitacion_id}/requisitos/{requisito_id}` → `Requisito` con el documento, la cita
  (`texto_literal`, `pagina`, `fragmento_citado`) y el estado de revisión.
- `Ejecucion.etapas[validacion]` añade `por_estado: {"validado_automaticamente": n, "pendiente_revision": n}`.

## Decisions

- El fragmento citado es el texto del bloque que contiene la cita y sus bloques vecinos de la misma página, el mismo
  criterio que S1-11b usa para los fragmentos del proceso.
- El caso sembrado «la condición no se desprende del fragmento» está en `SINT-pliego.pdf`: S1-06 añade a la fábrica
  una propuesta cuyo tipo no se desprende de su página. Se graba con `make grabar` como en S1-06.
- La regla de estado tiene 100 % de ramas (es `dominio`).
