## 1. Tareas

- [ ] 1.1 `revision_unidad` en `NuevoTrabajo` y en `huella_trabajo`, solo cuando es mayor que 1, y el estado del
  documento derivado de su revisión más alta (100 % de ramas en `dominio`)
- [ ] 1.2 Migración de `documentos.revision`, `requisitos.revision_extraccion` y `trabajos.revision_unidad` (campo
  en `Trabajo`); `encolar_pendientes` mira la revisión actual; la relectura salta la caché de OCR; actualizar
  ADR-008 §3.7
- [ ] 1.3 Escritura de la extracción que conserva las filas por huella y marca las que ya no aparecen
- [ ] 1.4 `reextraer_documento` y `POST …/documentos/{d}/reextraer` con `escribir_en_borrador`
- [ ] 1.5 `Documento.revision`, `Requisito.en_ultima_extraccion` y «cuenta» en la publicación, los pendientes, el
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

Ninguna todavía. El PR de la historia anota aquí lo que se aparte de `## Public interface` (L3).
