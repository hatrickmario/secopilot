## 1. Tareas

- [x] 1.1 `pdfplumber==0.11.11` en las dependencias (`uv add`): cambia `uv.lock` en un paquete de IA (HITL-4)
- [x] 1.2 `leer_pdf` con bloques, cajas, filas de tabla y páginas sin texto
- [x] 1.3 Migración de `bloques`; etapa `lectura` registrada en la cola con su efecto de fallo
- [x] 1.4 Ruta de bloques y campos nuevos de `Documento`; regenerar `backend/openapi.json`
- [x] 1.5 Fábrica: tabla y páginas sin texto en `pliego_sint`
- [x] 1.6 PR con `## Evaluación local`: salida de la fila de S1-05 de `make comprobar-local` (close de S1: «Evaluación local» de #66)
- [x] 1.7 La etapa `lectura` no escribe sus bloques por su cuenta: devuelve el resultado y `cerrar` lo escribe en la
  misma transacción que comprueba `token_reclamo` (criterio de aceptación de EBI-66, decisión de MJ del 15-dic). Si el
  trabajo se reencoló por latido vencido, el resultado tardío se descarta entero: un worker vencido que intenta cerrar
  no deja bloques escritos (prueba unitaria en memoria y de integración contra la cola real)
- [x] 1.8 El texto girado se lee con las letras en orden. Las filas de una tabla son las de la página tal como se ve,
  aunque sus celdas lleven el texto en vertical, y las cajas son las de la página sin girar. Lo encontró la evaluación
  local de S1-06 en la matriz de riesgos del pliego de la demo (páginas 54 y 55), cuyo texto quedaba al revés
- [x] 1.9 Correcciones de Gate 2 sobre la 1.8: el origen de la hoja no desplaza el texto girado, un cuerpo de letra
  negativo no invierte un texto derecho, y cada párrafo girado va entero y en su orden de lectura

## 2. Lista de pruebas

Aceptación en `backend/tests/aceptacion/test_leer_pdf.py`, con `@pytest.mark.fr("FR-05")` y
`@pytest.mark.scenario`. Los PDF salen de la fábrica `SINT-`; la lectura se dispara adjuntando y drenando la cola.

- `leer-pdf:bloques-por-pagina`
- `leer-pdf:fragmentos-con-su-pagina`
- `leer-pdf:filas-de-tabla-sin-intercalar`
- `leer-pdf:pagina-sin-texto`
- `leer-pdf:pdf-ilegible`

Integración (G2, del dev, `backend/tests/integracion/test_lectura_mariadb.py`): la etapa `lectura` en la cola real y
un worker vencido que intenta cerrar sin dejar bloques. Comprobación local y HITL-4 (ingeniero): fila de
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
