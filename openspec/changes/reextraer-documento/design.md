# Design: reextraer-documento

## Context

ADR-008 §3.5 (`POST /licitaciones/{l}/documentos/{d}/reextraer`), §3.7 (huella e idempotencia de los trabajos) y la
huella de los requisitos de §3.5, con el linaje de S2-08. Diseño común en `backlog/sprints/S2-plan.md` §4.2
(`escribir_en_borrador`), §4.7 (`encolar_pendientes`, `documento_vigente`) y §4.8 (linaje). Va detrás de S2-08
(`operar-documentos`).

## Public interface

**API**

- `POST /api/v1/licitaciones/{licitacion_id}/documentos/{documento_id}/reextraer` (administración), sin cuerpo → 202
  `Documento`, con estado `en_cola` y la `revision` nueva.
- Errores (RFC 9457):
  - 404 `documento-no-encontrado`;
  - 409 `licitacion-publicada`;
  - 409 `documento-retirado`;
  - 409 `documento-en-proceso`, si el documento ya tiene algún trabajo de documento (`lectura`, `clasificacion` o
    `extraccion`) `pendiente` o `en_curso`; las `validacion` de sus requisitos no cuentan.
- `Documento` añade `revision: int`, desde 1, que sube con cada reextracción.
- `Requisito` añade `en_ultima_extraccion: bool`: verdadero si su `revision_extraccion` es la última revisión del
  documento con extracción `hecho` (no `documentos.revision`). Así, mientras dura una reextracción, las propuestas de
  la revisión anterior siguen contando. Para no cambiar el nombre que usan la interfaz y el harness (S2-09,
  S2-10), `documento_vigente` pasa a ser falso también cuando la propuesta no está en la última extracción. Una propuesta **cuenta** cuando `documento_vigente` es
  verdadero: su documento está vigente (S2-06) y la propuesta está en la última extracción. Solo las que cuentan entran en:
  - las condiciones de publicación;
  - los pendientes y `confirmar-pendientes`;
  - el filtro `solo_vigentes` de `GET …/requisitos`;
  - lo que ve una empresa.

**Servicios y cola (los usan las pruebas)**

- `secopilot.servicios.documentos.reextraer_documento(contenedor, licitacion_id, documento_id, *, owner_id) ->
  DocumentoConEstado`. Sube `documentos.revision` y encola la `lectura` de esa revisión dentro de
  `escribir_en_borrador` (§4.2).
- `NuevoTrabajo.revision_unidad: int = 1` y el mismo campo en `Trabajo` (columna `trabajos.revision_unidad`, la
  migración rellena 1). `huella_trabajo` lo incluye solo cuando es mayor que 1, así que las huellas de los trabajos
  que ya existen no cambian. `encolar_pendientes` (S2-06) pasa a mirar la revisión actual del documento. Toda la cadena del documento (`lectura`, `clasificacion`, `extraccion` y
  las `validacion` de sus requisitos) se encola con la revisión del documento.

## Decisions

- **Revisión por documento, no versión de la licitación.** Subir `version_extraccion` (ADR-008 §3.7) dejaría fuera de
  la versión vigente los trabajos de los demás documentos y obligaría a repetirlos. Por eso la licitación conserva su
  versión y el documento lleva su revisión. El estado del documento se deriva solo de los trabajos de su revisión más
  alta. `documentos_en_proceso` mira todos los trabajos `pendiente` o `en_curso` de la versión, como hoy.
- **Relectura.** La `lectura` de la revisión nueva lee el original de S3 y sustituye los bloques del documento, como
  ya hace al repetirse. También recalcula `codigos_aviso` (S2-06), la calidad (S2-04c) y el OCR. La relectura
  **salta la caché de OCR** (`forzar=True`): el criterio de MJ del 16-dic es releer para corregir una mala lectura, y
  la caché devolvería el mismo texto.
- **Escritura de la extracción** de la revisión `r`. Por cada propuesta:
  - Si ya hay una fila de ese documento con la misma huella, se conserva su `id` (y con él su decisión y los vínculos,
    que desde EBI-141 tienen clave foránea `ON DELETE RESTRICT`) y se actualizan `bloque_id`, `fragmento_citado`,
    `tipo`, `categoria`, `lectura_deficiente`, `estado_revision` (la validación se repite) y
    `revision_extraccion = r`.
  - Si no la hay, se inserta.
  - Las filas con `revision_extraccion < r` dejan de contar: `en_ultima_extraccion = false`. Nunca se borran. Su
    `bloque_id` puede apuntar a un bloque que ya no existe tras la relectura; el detalle usa el `fragmento_citado`
    guardado. `ExtraccionFila` (descartados y `paginas_sin_extraer`) se sustituye por la de la revisión `r`.
  - Columna nueva `requisitos.revision_extraccion` (la migración rellena 1).
  - La validación se repite para las que cuentan. La decisión de administración, guardada por (`licitacion_id`,
    `huella`), se une al leer y manda sobre la validación, como hoy.
- **Clasificación.** Si la etapa está activa, la relectura la repite. La corrección del usuario (S2-05) se conserva,
  porque está en columnas aparte.
- **Vigencia.** Reextraer un documento `sustituido` relee y clasifica, pero `encolar_pendientes` no encola su
  extracción mientras no esté vigente (S2-06).

## Respuestas de la lectura en frío (DoR, 19-dic)

Mandan sobre lo anterior de este archivo.

1. **Campos de la fila conservada.** Se actualizan `bloque_id`, `fragmento_citado`, `tipo`, `categoria`,
   `lectura_deficiente`, `estado_revision` (la validación se repite) y `revision_extraccion`; se conservan `id` y la
   decisión. Las filas que ya no aparecen pueden apuntar a un bloque borrado: el detalle usa el fragmento guardado.
2. **`en_ultima_extraccion`.** `revision_extraccion` igual a la última revisión del documento con extracción `hecho`,
   no a `documentos.revision`. Mientras dura la reextracción, o si el documento está sustituido y no se extrae, siguen
   contando las de la revisión anterior. `encolar_pendientes` mira la revisión actual (S2-06, respuesta 2).
3. **Código.** `documento-no-encontrado`.
4. **Migración.** Incluye `trabajos.revision_unidad` y el campo en `Trabajo`, además de `documentos.revision` y
   `requisitos.revision_extraccion`.
5. **Integración del vínculo.** Los vínculos solo existen en licitaciones publicadas, y reextraer exige un borrador.
   La integración comprueba la conservación del `id` de la fila; la de un vínculo se quita. Desde EBI-141 la clave
   foránea `ON DELETE RESTRICT` impediría borrar una fila vinculada.
6. **Aviso.** `propuestas_de_documento_no_vigente` solo sale para documentos no vigentes (S2-06, respuestas finales),
   no por propuestas de un documento vigente que ya no están en su última extracción.
7. **Caché de OCR.** La relectura la salta (`forzar=True`), para cumplir el criterio de MJ.
8. **`ExtraccionFila` y `trabajo_fallido_id`.** Se sustituyen por los de la revisión más alta: descartados,
   `paginas_sin_extraer` y el trabajo fallido de S2-08 se miran en esa revisión.
9. **ADR-008 §3.7.** `version_extraccion` no sube con una reextracción; el PR actualiza ese párrafo
   (`docs/adr/ADR-008-backend-api.md` entra en el Contact set).
10. **`documento-en-proceso`.** Cuenta solo los trabajos cuya unidad es el documento; las `validacion` no.
