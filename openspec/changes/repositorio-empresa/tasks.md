## 1. Tareas

- [x] 1.0 Migración: `documentos` con `tipo_propietario`, `owner_id`, `licitacion_id` nulo y `ambito_id` generado (ver design, respuesta 1)
- [x] 1.1 Fábrica de los certificados `SINT-A`
- [x] 1.2 Ámbito `repositorio` en la cola con la etapa `lectura`
- [x] 1.3 Servicio y rutas de `/repositorio/documentos` con `owner_id` de la sesión
- [x] 1.4 Regenerar `backend/openapi.json`

## 2. Lista de pruebas

Aceptación en `backend/tests/aceptacion/test_repositorio_empresa.py`, con `@pytest.mark.scenario` y
`@pytest.mark.fr("FR-02")` (carga), `fr("FR-03")` (guardado y lectura) o `fr("FR-27")` (aislamiento):

- `repositorio-empresa:certificados-cargados-y-leidos` → FR-03
- `repositorio-empresa:pagina-sin-texto-del-certificado` → FR-03
- `repositorio-empresa:carga-en-segundo-plano` → FR-02
- `repositorio-empresa:otra-empresa` → FR-27
- `repositorio-empresa:administracion` → FR-27

Integración (G2, del dev): aislamiento con dos perfiles en MariaDB y S3. Comprobación local (ingeniero): fila de S1-09a.

## Contact set

- `backend/src/secopilot/api/**`
- `backend/src/secopilot/contrato/**`
- `backend/src/secopilot/servicios/**`
- `backend/src/secopilot/persistencia/**`
- `backend/src/secopilot/trabajos/**`
- `backend/src/secopilot/dominio/**`
- `backend/alembic/versions/**`
- `backend/openapi.json`
- `backend/tests/fabricas/**`

## Contracts changed

- POST /api/v1/repositorio/documentos
- GET /api/v1/repositorio/documentos
- GET /api/v1/repositorio/documentos/{documento_id}/contenido
