## 1. Tareas

- [ ] 1.1 `pdfplumber==0.11.11` en las dependencias (`uv add`): cambia `uv.lock` en un paquete de IA (HITL-4)
- [ ] 1.2 `leer_pdf` con bloques, cajas, filas de tabla y páginas sin texto
- [ ] 1.3 Migración de `bloques`; etapa `lectura` registrada en la cola con su efecto de fallo
- [ ] 1.4 Ruta de bloques y campos nuevos de `Documento`; regenerar `backend/openapi.json`
- [ ] 1.5 Fábrica: tabla y páginas sin texto en `pliego_sint`
- [ ] 1.6 PR con `## Evaluación local`: salida de la fila de S1-05 de `make comprobar-local`

## 2. Lista de pruebas

Aceptación en `backend/tests/aceptacion/test_leer_pdf.py`, con `@pytest.mark.fr("FR-05")` y
`@pytest.mark.scenario`. Los PDF salen de la fábrica `SINT-`; la lectura se dispara adjuntando y drenando la cola.

- `leer-pdf:bloques-por-pagina`
- `leer-pdf:fragmentos-con-su-pagina`
- `leer-pdf:filas-de-tabla-sin-intercalar`
- `leer-pdf:pagina-sin-texto`
- `leer-pdf:pdf-ilegible`

Integración (G2, del dev): la etapa `lectura` en la cola real. Comprobación local y HITL-4 (ingeniero): fila de
S1-05.

## Contact set

- `backend/src/secopilot/lectores/**`
- `backend/src/secopilot/trabajos/**`
- `backend/src/secopilot/servicios/**`
- `backend/src/secopilot/persistencia/**`
- `backend/src/secopilot/api/**`
- `backend/src/secopilot/contrato/**`
- `backend/src/secopilot/dominio/**`
- `backend/alembic/versions/**`
- `backend/openapi.json`
- `backend/pyproject.toml`
- `backend/uv.lock`
- `backend/tests/fabricas/**`

## Contracts changed

- GET /api/v1/licitaciones/{licitacion_id}/documentos/{documento_id}/bloques
- `Documento`: campos opcionales `paginas`, `paginas_requieren_ocr` y `causa_fallo`
- `Bloque`: `{id, documento_id, pagina, orden, tipo, texto, caja}`
