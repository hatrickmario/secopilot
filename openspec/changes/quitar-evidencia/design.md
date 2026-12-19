# Design: quitar-evidencia

## Context

ADR-008 §3.5 (rutas de postulaciones) y §3.7 (estado del documento derivado de sus trabajos). Análisis y alternativas
en el [comentario del PR #74](https://github.com/hatrickmario/secopilot/pull/74#issuecomment-7808248311). Código de
partida: `servicios.postulaciones.asociar_evidencias` (lanza `QuitarNoDisponible`) y `confirmar_postulacion` (lanza
`EvidenciasEnProceso`).

## Public interface

- `PUT /api/v1/postulaciones/{postulacion_id}/requisitos/{requisito_id}/evidencias` con `{"documento_ids": [...]}`
  (hasta 200, también vacía) → 200 `Evidencias` con la lista guardada, en el orden pedido y sin repetidos.
  - Los documentos que dejan de estar en la lista se desvinculan.
  - Los nuevos siguen exigiendo estar procesados e indexados (409 `documento-no-vinculable` con su `estado`).
  - Todo o nada, como hoy.
  - 404 y 409 `postulacion-enviada` no cambian.
  - Desaparece el 409 `quitar-no-disponible`: se quita del OpenAPI y de `api/errores.py`.
- `POST /api/v1/postulaciones/{postulacion_id}/confirmar` puede responder 409 `evidencia-ilegible`, con el campo
  `documento_ids: [UUID]`: las evidencias vinculadas cuyo documento está en `error_lectura` o en `indexacion_fallida`,
  ordenadas por id.
- `servicios.postulaciones` cambia `QuitarNoDisponible` por un reemplazo y añade
  `EvidenciaIlegible(documento_ids: list[UUID])`.
- Datos de prueba: el tester provoca una lectura fallida cargando en el repositorio un archivo con firma de PDF
  ilegible (bytes `%PDF-` seguidos de basura; `lectura:pdf_ilegible`, como en `leer-pdf`). La evidencia nueva se
  vincula con `POST …/evidencias`, que vincula antes de leer.

## Decisions

- Si hay a la vez evidencias ilegibles y evidencias en proceso, gana `evidencia-ilegible`: es la que exige que la
  empresa haga algo. `evidencias-en-proceso` sigue para lo que solo hay que esperar.
- `indexacion_fallida` cuenta como ilegible: tampoco se puede valorar (ADR-008 §3.7, «no se puede vincular como
  evidencia hasta reintentar»).
- Quitar borra el vínculo de `vinculos` en la postulación en borrador. Las enviadas no se tocan, así que conservan sus
  evidencias (flujo de empresa).

## Respuestas de la lectura en frío (DoR, 19-dic)

1. **Integración.** `backend/tests/integracion/**` entra en el Contact set.
2. **Prueba existente.** `test_no_se_puede_quitar_un_vinculo_existente` (`test_abrir_postulacion.py`) afirma el
   comportamiento que desaparece. El tester de esta historia la quita en su commit; la sustituye
   `quitar-evidencia:quitar-una-evidencia`. La spec de `abrir-postulacion` no dice nada de quitar, así que no lleva
   `MODIFIED`.
3. **Spec viva.** El change trae `## MODIFIED` de `confirmar-analisis` («Evidencias procesadas antes de confirmar»):
   en proceso da `evidencias-en-proceso`; fallida, `evidencia-ilegible`.
4. **Campo del 409.** `documento_ids`, una lista (decisión P20 de S2-plan). La spec ya lo dice así.
5. **ADR-008.** Esta historia actualiza §3.5 (`PUT` reemplaza la lista; `confirmar` con `evidencia-ilegible`);
   `docs/adr/ADR-008-backend-api.md` entra en el Contact set.
6. **Carrera al confirmar.** El dev comprueba que `EvidenciasCambiadas` detecta también un vínculo quitado. Si solo
   ve los añadidos, la comprobación pasa a comparar la lista completa de vínculos de la postulación.
