## 1. Tareas

- [ ] 1.1 `calcular_vigencia`, `codigos_en_texto` y `avisos` en `dominio/precedencia.py` (100 % de ramas)
- [ ] 1.2 Migración de `documentos.codigos_aviso`; los códigos se calculan en la etapa `lectura` y viajan en
  `ResultadoLectura`
- [ ] 1.3 `servicios.precedencia`: `cargar_reglas`, `vigencias` y `encolar_pendientes`; la cola encola la
  `extraccion` de un documento de licitación a través de `encolar_pendientes`, y la etapa comprueba la vigencia al
  empezar (`ExtraccionOmitida`: `cerrar` borra el trabajo y emite `secopilot.extraccion_omitida`)
- [ ] 1.4 `Documento.vigencia` calculada, `Requisito.documento_vigente`, filtro `solo_vigentes`, `confirmar-pendientes`,
  condiciones de publicación y catálogo con solo los vigentes
- [ ] 1.5 `Licitacion.avisos`; regenerar `backend/openapi.json`

## 2. Lista de pruebas

Aceptación en `backend/tests/aceptacion/test_precedencia_documentos.py`, con `@pytest.mark.fr("FR-06")` (y `FR-01`
en la de publicar) y `@pytest.mark.scenario`. Sin modelo ni OCR: la clasificación se siembra con `PATCH …/documentos/{d}`
(S2-05) o en el almacén, y los bloques con la fábrica `carpeta_proceso_sint()`. La extracción, cuando hace falta, usa
`ClienteSimulado`.

- `precedencia-documentos:proyecto-sustituido-por-su-definitivo`
- `precedencia-documentos:proyecto-sin-definitivo`
- `precedencia-documentos:varias-versiones-de-un-mismo-rol`
- `precedencia-documentos:vigencia-fijada-por-administracion`
- `precedencia-documentos:adenda-vigente`
- `precedencia-documentos:resultado-independiente-del-orden`
- `precedencia-documentos:documento-sustituido-con-propuestas`
- `precedencia-documentos:documento-que-vuelve-a-estar-vigente`
- `precedencia-documentos:fuente-faltante-del-cuestionario`
- `precedencia-documentos:cuestionario-adjunto`
- `precedencia-documentos:proponentes-plurales`
- `precedencia-documentos:terminos-en-un-documento-sustituido`
- `publicar-licitacion:pendientes-de-un-documento-sustituido` → `fr("FR-01")`

Unitarias (del dev): tabla de casos de `calcular_vigencia` (cero, uno o varios proyectos y definitivos por rol,
retirados, vigencia del usuario, sin rol) y de `codigos_en_texto` (mayúsculas, espacios, subcadena).

Integración (G2, del dev): `encolar_pendientes` en la cola real y el recálculo tras un `PATCH`.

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

- GET /api/v1/licitaciones/{licitacion_id}: campo `avisos` (`Aviso`)
- GET /api/v1/licitaciones/{licitacion_id}/requisitos: campo `documento_vigente` y filtro `solo_vigentes`
- POST /api/v1/licitaciones/{licitacion_id}/requisitos/confirmar-pendientes: solo documentos vigentes
- POST /api/v1/licitaciones/{licitacion_id}/publicar: las condiciones cuentan solo los documentos vigentes
- `Documento.vigencia`: el valor del sistema pasa a ser el calculado

## Desviaciones

Ninguna todavía. El PR de la historia anota aquí lo que se aparte de `## Public interface` (L3).
