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

## Respuestas de la lectura en frío (DoR, 15-dic)

1. **Fallo del modelo.** El trabajo `validacion` queda `fallido` con su causa, y el requisito queda
   `pendiente_revision` con motivo «validación fallida».
   - El estado del documento no cambia, porque no cuenta los trabajos de `validacion` (`cola-trabajos`, respuesta 3).
   - El avance lo muestra entre los `fallidos`.
2. **Fragmento citado.** Es el texto de tres bloques de la página, unidos con `\n`: el bloque donde empieza la cita,
   el anterior y el siguiente. En el borde de la página van solo los que existen. S1-11b usa la misma regla, y la
   define este change.
3. **Caso sembrado.**
   - La propuesta se localiza por `texto_literal == REQUISITO_SEMBRADO_S1_07` (`extraer-requisitos`, respuesta 4).
   - El escenario «Propuesta no respaldada» es una defensa: usa `ClienteSimulado` con `respalda: false` y no
     depende de lo que conteste el modelo real.
   - Con la grabación solo se comprueba la forma: cada requisito queda en uno de los dos estados y lleva su motivo.
   - El prompt comprueba tipo, categoría y condición; el sembrado ejercita el tipo.
4. **Contrato del registro.**
   - `Ejecucion.etapas` es una lista de `{etapa, …, por_estado: {validado_automaticamente: int,
     pendiente_revision: int} | null}`. Se añade a `Contracts changed`.
   - Cuándo termina una ejecución: `registro-ejecuciones`, respuesta 5.
5. **Ruta de detalle.**
   - `GET …/requisitos/{requisito_id}` se añade a ADR-008 §3.5 en el PR de la historia.
   - Si el requisito no existe: 404 `requisito-no-encontrado`.
6. **Detalles.**
   - El prompt recibe `texto_literal`, `tipo`, `categoria`, `pagina` y `fragmento_citado`.
   - El detalle da `documento_id` y `documento_nombre`.
   - La etiqueta es la de ADR-008: «Validado automáticamente». El issue se corrige.
