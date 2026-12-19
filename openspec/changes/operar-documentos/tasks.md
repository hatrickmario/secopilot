## 1. Tareas

- [ ] 1.1 Migración de `documentos.linaje_id` (relleno con `id`), `reemplaza_a`, `reemplazado_por` y `retirado_en`
- [ ] 1.2 `huella_requisito` con el linaje (100 % de ramas en `dominio`) y la vigencia `retirado`
- [ ] 1.3 `retirar_documento` y `DELETE …/documentos/{d}` con `escribir_en_borrador`
- [ ] 1.4 `reemplazar_documento` y `PUT …/documentos/{d}` sobre la subida común
- [ ] 1.5 `reintentar_trabajo` y `POST …/trabajos/{t}/reintentar`; `Documento.trabajo_fallido_id`
- [ ] 1.6 `reconciliar_documentos_sin_trabajo` (`@acceso_global`), que también encola las extracciones que faltan, y
  su llamada desde el worker
- [ ] 1.8 Fábrica `pliego_sint_variante(sufijo)`; retirar un ZIP retira sus hijos; actualizar ADR-008 §3.5 y §3.7
- [ ] 1.7 Regenerar `backend/openapi.json`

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

Ninguna todavía. El PR de la historia anota aquí lo que se aparte de `## Public interface` (L3).
