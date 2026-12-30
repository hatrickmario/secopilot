## 1. Tareas

- [x] 1.1 `revision_unidad` en `NuevoTrabajo` y en `huella_trabajo`, solo cuando es mayor que 1, y el estado del
  documento derivado de su revisión más alta (100 % de ramas en `dominio`)
- [x] 1.2 Migración de `documentos.revision`, `requisitos.revision_extraccion` y `trabajos.revision_unidad` (campo
  en `Trabajo`); `encolar_pendientes` mira la revisión actual; la relectura salta la caché de OCR; actualizar
  ADR-008 §3.7
- [x] 1.3 Escritura de la extracción que conserva las filas por huella y marca las que ya no aparecen
- [x] 1.4 `reextraer_documento` y `POST …/documentos/{d}/reextraer` con `escribir_en_borrador`
- [x] 1.5 `Documento.revision`, `Requisito.en_ultima_extraccion` y «cuenta» en la publicación, los pendientes, el
  filtro y el catálogo; regenerar `backend/openapi.json`

## 2. Lista de pruebas

Aceptación en `backend/tests/aceptacion/test_reextraer_documento.py`, con `@pytest.mark.fr("FR-30")` (`FR-01` en solo
borrador) y `@pytest.mark.scenario`. Con `ClienteSimulado`, guionado para la extracción original y la reextracción. El
texto leído distinto se consigue sustituyendo el original en el almacén de objetos en memoria por una variante de
`pliego_sint_s1()` con la misma huella de documento. Ninguna prueba llama al modelo real ni necesita grabaciones.

- `reextraer-documento:reextraer-un-documento`
- `reextraer-documento:documento-en-procesamiento-durante-la-reextraccion`
- `reextraer-documento:propuesta-con-la-misma-huella`
- `reextraer-documento:propuesta-que-ya-no-aparece`
- `reextraer-documento:texto-leido-distinto`
- `reextraer-documento:reextraer-en-una-licitacion-publicada` → `fr("FR-01")`

Unitarias (del dev): `huella_trabajo` con y sin revisión (la huella con revisión 1 es la de antes) y el estado derivado
con trabajos de dos revisiones.

Integración (G2, del dev): la reextracción en la cola real, con la escritura por huella en MariaDB que conserva el `id`
de la fila (sin vínculo: los vínculos solo existen en publicadas).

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

- POST /api/v1/licitaciones/{licitacion_id}/documentos/{documento_id}/reextraer
- `Documento`: campo `revision`
- `Requisito`: campo `en_ultima_extraccion`; las condiciones de publicación, los pendientes y el catálogo cuentan
  solo las propuestas de la última extracción

## Desviaciones

- Reintentar un trabajo `fallido` de una revisión anterior del documento: 409 `trabajo-no-fallido`, como si ya no fuera
  reintentable. Una `validacion` se compara con la `revision_extraccion` de su requisito, no con la revisión del
  documento: la de una propuesta que sigue contando se puede reintentar.
- Si falla el encolado no queda la revisión subida: revisión, `lectura` y `version_cambios` van en una transacción
  (`AlmacenTrabajos.reextraer`), como `reabrir`, así que no hace falta compensar. El servicio anota además antes, con
  `escribir_en_borrador(orden="anotar_antes")`. La reconciliación busca documentos sin trabajo en su revisión actual.
- Reextraer un ZIP: 409 `documento-no-reextraible`, código nuevo; ninguno de los existentes encajaba.
- Orden de errores: 404, `licitacion-publicada`, `documento-retirado`, `documento-no-reextraible`,
  `documento-en-proceso`.
- Un documento sustituido se puede releer y no impide publicar: el cierre de una relectura (revisión 2 o más) de una
  licitación ya publicada se descarta.
- Dos reextracciones a la vez: la comprobación y la subida de revisión son atómicas con las filas bloqueadas.
- `PATCH` de una propuesta que ya no está en la última extracción: se admite, como hoy el de una propuesta de un
  documento no vigente.
- Columna `extracciones.revision`, además de las tres del design: es la última extracción escrita. Sacarla de los
  trabajos `hecho` no vale: uno descartado u omitido también queda `hecho`, y una extracción sin propuestas no deja filas.
- La `extraccion` de una revisión anterior que cierre tarde se omite, y una `validacion` anterior no pisa la propuesta
  que reescribió una extracción posterior.
- El avance de la licitación cuenta, de cada unidad, los trabajos de su revisión más alta, y no cuenta las
  `validacion` de las propuestas que ya no están en la última extracción.
- La relectura salta la caché de OCR de lecturas anteriores, pero su reintento reutiliza las páginas que ya leyó esa
  revisión: se guardan además con una clave propia del documento y la revisión.
- `persistencia/interbloqueos.py` reintenta también el error 1020.

Decisión de MJ (30-dic), sobre el punto que quedaba pendiente:

- Si al reextraer el modelo rechaza una página, los requisitos que esa página ya tenía y contaban se conservan y siguen
  contando, mientras su texto literal siga en los bloques releídos: mismo `id`, decisión, tipo y categoría, con el
  bloque, el localizador y la lectura de la relectura, y se revalidan. Si el texto leído cambió y ya no está, dejan de
  contar. La página sigue en `paginas_sin_extraer`, y rechazarlas todas sigue siendo un fallo.

Comportamiento conocido, sin cambio de código:

- Si la extracción de la revisión 2 falla después de releer, el requisito conserva un `bloque_id` que ya no existe.
- El registro de la ejecución suma las dos pasadas.
