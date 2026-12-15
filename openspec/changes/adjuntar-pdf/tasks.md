## 1. Tareas

- [ ] 1.1 reportlab 5.1.3 y Pillow 13.0.0 en el grupo `dev` (`uv add --dev`); fábrica `backend/tests/fabricas/pdf.py`
- [ ] 1.2 `AlmacenObjetos` (S3 y en memoria) con `owner_id` de palabra clave
- [ ] 1.3 Migración de `documentos` con índice único (`licitacion_id`, `huella_sha256`)
- [ ] 1.4 Servicio de subida: extensión, firma, tamaño, duplicado y trabajo `lectura` en cola
- [ ] 1.5 Rutas de documentos y de contenido; regenerar `backend/openapi.json`
- [ ] 1.6 `secopilot.harness.comprobaciones_locales` y la fila de S1-04 en `eval/comprobaciones-locales.md`
  (la fila ya la escribe el PR de planning)

## 2. Lista de pruebas

Aceptación en `backend/tests/aceptacion/test_adjuntar_pdf.py`, con `@pytest.mark.fr("FR-02")` y
`@pytest.mark.scenario`:

- `adjuntar-pdf:pdf-adjuntado`
- `adjuntar-pdf:duplicado-por-huella`
- `adjuntar-pdf:formato-no-admitido`
- `adjuntar-pdf:firma-que-no-coincide`
- `adjuntar-pdf:tamano-excedido` → límite reducido en el `Contenedor`
- `adjuntar-pdf:empresa-adjuntando`

Integración (G2, del dev): guardar y recuperar en Versity S3 con el mismo SHA-256; duplicado en MariaDB.
Comprobación local (ingeniero): fila de S1-04 de `eval/comprobaciones-locales.md`.

## Contact set

- `backend/src/secopilot/api/**`
- `backend/src/secopilot/contrato/**`
- `backend/src/secopilot/servicios/**`
- `backend/src/secopilot/dominio/**`
- `backend/src/secopilot/persistencia/**`
- `backend/src/secopilot/harness/**`
- `backend/alembic/versions/**`
- `backend/openapi.json`
- `backend/pyproject.toml`
- `backend/uv.lock`
- `backend/tests/fabricas/**`

## Contracts changed

- POST /api/v1/licitaciones/{licitacion_id}/documentos
- GET /api/v1/licitaciones/{licitacion_id}/documentos
- GET /api/v1/licitaciones/{licitacion_id}/documentos/{documento_id}/contenido
