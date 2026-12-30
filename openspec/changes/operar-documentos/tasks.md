## 1. Tareas

- [x] 1.1 Migración de `documentos.linaje_id` (relleno con `id`), `reemplaza_a`, `reemplazado_por` y `retirado_en`
- [x] 1.2 `huella_requisito` con el linaje (100 % de ramas en `dominio`) y la vigencia `retirado`
- [x] 1.3 `retirar_documento` y `DELETE …/documentos/{d}` con `escribir_en_borrador`
- [x] 1.4 `reemplazar_documento` y `PUT …/documentos/{d}` sobre la subida común
- [x] 1.5 `reintentar_trabajo` y `POST …/trabajos/{t}/reintentar`; `Documento.trabajo_fallido_id`
- [x] 1.6 `reconciliar_documentos_sin_trabajo` (`@acceso_global`), que también encola las extracciones que faltan, y
  su llamada desde el worker
- [x] 1.8 Fábrica `pliego_sint_variante(sufijo)`; retirar un ZIP retira sus hijos; actualizar ADR-008 §3.5 y §3.7
- [x] 1.7 Regenerar `backend/openapi.json`

## 2. Lista de pruebas

Aceptación en `backend/tests/aceptacion/test_operar_documentos.py`, con `@pytest.mark.fr("FR-30")` (`FR-02` en
agregar, `FR-01` en solo borrador) y `@pytest.mark.scenario`. Con `ClienteSimulado` y la fábrica `pliego_sint_s1()` y
sus variantes. La lectura fallida usa un PDF cifrado o ilegible de las fábricas, y para que el reintento se lea se
sustituye el original en el almacén de objetos en memoria.

- `operar-documentos:agregar-a-un-borrador-procesado` → `fr("FR-02")`
- `operar-documentos:retirar-un-documento`
- `operar-documentos:retirar-el-ultimo-documento`
- `operar-documentos:reemplazar-un-documento`
- `operar-documentos:reemplazo-que-conserva-las-decisiones`
- `operar-documentos:reemplazar-por-el-mismo-archivo`
- `operar-documentos:reintentar-una-lectura-fallida`
- `operar-documentos:la-lectura-vuelve-a-fallar`
- `operar-documentos:reintentar-un-trabajo-que-no-fallo`
- `operar-documentos:reconciliar-un-documento-sin-trabajo`
- `operar-documentos:operar-en-una-licitacion-publicada` → `fr("FR-01")`

Unitarias (del dev): `huella_requisito` con el linaje y la huella anterior igual tras la migración. Prueba de
arquitectura: `reconciliar_documentos_sin_trabajo` está en `ACCESO_GLOBAL`.

Integración (G2, del dev): retirar, reemplazar y reintentar con la cola y la precedencia en MariaDB, y la migración del
linaje sobre filas existentes.

## Contact set

- `backend/src/secopilot/api/**`
- `backend/src/secopilot/contrato/**`
- `backend/src/secopilot/servicios/**`
- `backend/src/secopilot/dominio/**`
- `backend/src/secopilot/persistencia/**`
- `backend/src/secopilot/trabajos/**`
- `backend/alembic/versions/**`
- `backend/openapi.json`
- `backend/tests/fabricas/**`
- `backend/tests/unitarias/**`
- `backend/tests/integracion/**`
- `backend/tests/e2e/**`
- `docs/adr/ADR-008-backend-api.md`

## Contracts changed

- DELETE /api/v1/licitaciones/{licitacion_id}/documentos/{documento_id}
- PUT /api/v1/licitaciones/{licitacion_id}/documentos/{documento_id}
- POST /api/v1/licitaciones/{licitacion_id}/trabajos/{trabajo_id}/reintentar
- `Documento`: campos `reemplaza_a` y `reemplazado_por`
- `Documento`: campo `trabajo_fallido_id`
- `Requisito.huella`: calculada con el linaje del documento
- `TrabajoReintentado` (nuevo), respuesta 202 de `reintentar`
- `Problema`: campo `causa` en `archivo-rechazado`

## Desviaciones

- `vigencia` de un documento sin clasificar ni corregir: era siempre `null`; ahora es `vigente` en el listado una vez
  extraídos sus requisitos (lo exige `test_retirar_un_zip_…`). Con la clasificación activa no se da el caso.
- `DELETE` devuelve `vigencia.efectivo = "retirado"` también en un ZIP.
- Reemplazar un ZIP retira el anterior y sus hijos. Lo que el ZIP nuevo trae igual no da `duplicado`: la fila pasa a
  él (`origen_zip_id`, nombre, ruta, sin `retirado_en` ni `reemplazado_por`) y conserva id, linaje, requisitos,
  decisiones y original; se le vuelve a encolar lo que se omitió. Se recorre toda la cadena `reemplaza_a`: los hijos
  que retiró el reemplazo de cada ZIP y los archivos sueltos reemplazados (también `a.pdf` por un ZIP que trae ese
  `a.pdf`; el ZIP conserva su `reemplaza_a`). Lo retirado a mano sigue dando `duplicado`. Los archivos que cambian no
  heredan linaje. Reemplazar un hijo de un ZIP se permite: el nuevo es un documento suelto.
- Entre reemplazar un ZIP y expandirlo sus hijos están retirados: si el definitivo va dentro, el proyecto vuelve a
  estar vigente y se pide su extracción, hasta que se clasifica el hijo nuevo. Con un ZIP ilegible, el proyecto queda
  vigente.
- Una etapa omitida por retirado cuyo documento ya se recuperó al cerrar queda `pendiente`, no se borra.
- El documento nuevo de un reemplazo hereda como valores del sistema el rol, la versión y las categorías del anterior,
  provisionales hasta que su `clasificacion` los sobrescriba, además de las correcciones del usuario. Con la
  clasificación activa y sin rol ni vigencia del usuario, mientras no termina da `documentos_en_proceso` y, si falla,
  `documentos_sin_clasificar`, aunque lo heredado lo dé por sustituido. Si falla su `lectura` no impide publicar, como
  cualquier documento; el anterior sigue retirado y lo sustituido por lo heredado sigue sustituido.
- Reintentar un trabajo de un documento retirado: 409 `documento-retirado`; su `trabajo_fallido_id` es `null`.
- Los trabajos de un documento retirado no impiden publicar. Ninguna etapa suya se ejecuta, tampoco la `lectura`: se
  borra el trabajo, así que un documento retirado antes de leerse queda `en_cola`.
- `trabajo_fallido_id` es el del trabajo que explica el estado actual: el de una clasificación fallida con rol ya fijado
  no cuenta.
- La reconciliación devuelve la suma de lecturas y extracciones encoladas; revisa todas las licitaciones en borrador.
- Hallazgo 30: retirar o reemplazar purga `ocr_paginas` de esa huella y propietario si ningún documento sin retirar la
  tiene. Hallazgo 26: ADR-008 §3.5 aclara que la huella usa linaje, unidad y texto. Hallazgo 15: retirar un ZIP retira
  sus hijos.
- `Requisito.huella` mantiene en su descripción la cláusula de los pares citados de las tablas (EBI-135).
- Reemplazar crea el nuevo y retira el anterior en una sola transacción del repositorio (anotando antes con
  `escribir_en_borrador`); si no se puede encolar su `lectura`, se deshace entero.
