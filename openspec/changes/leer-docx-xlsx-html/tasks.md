## 1. Tareas

- [ ] 1.1 `uv add` de python-docx 1.2.0, openpyxl 3.1.5 y html5lib 1.1; `uv add --group dev` de `types-openpyxl` y
  `types-html5lib`
- [ ] 1.2 `lectores/comun.py` (`Lectura`, `Unidad`, `BloqueLeido`) y adaptar `leer_pdf` sin cambiar sus bloques
- [ ] 1.3 `lectores/docx.py`, `lectores/xlsx.py` y `lectores/html.py`, con sus unidades y localizadores
- [ ] 1.4 Migración: `bloques.localizador` (`String(255)`, relleno `p. N` en los existentes), `bloques.caja` nulable,
  `bloques.seccion` nulable, `requisitos.localizador` y `documentos.formato`
- [ ] 1.5 La etapa `lectura` elige el lector por formato; la extracción guarda el localizador del requisito
- [ ] 1.6 `formatos_admitidos`, `formatos_admitidos_repositorio` (sin `html`) y firmas de `docx`, `xlsx` y `html`;
  `.htm` como `html`; `subida.py` elige la lista por destino
- [ ] 1.7 Campos nuevos de `Bloque`, `Requisito` y `Documento`; regenerar `backend/openapi.json`
- [ ] 1.8 Fábricas `docx.py`, `xlsx.py` y `html.py` con las firmas del `design.md`
- [ ] 1.9 Rutina `S2-03-formatos` en `harness/comprobaciones_locales.py`: adjunta el DOCX de CO1.NTC.8064830, el
  XLSX de CO1.NTC.10040840 e `Index.html` de CO1.NTC.10633812 e informa, por archivo, de los bloques por tipo y de
  cuántos tienen el localizador vacío (debe ser 0). Los 3 fragmentos los comprueba a mano el ingeniero (fila del PR
  de planning)
- [ ] 1.10 PR con `## Evaluación local`: fila `S2-03-formatos` y `S1-06-extraccion` sin regresión

## 2. Lista de pruebas

Aceptación en `backend/tests/aceptacion/test_leer_docx_xlsx_html.py`, con `@pytest.mark.fr("FR-05")` (y
`fr("FR-02")` en las de formatos y orígenes) y `@pytest.mark.scenario`. La lectura se dispara adjuntando y drenando la
cola; la extracción usa `ClienteSimulado`.

- `leer-docx-xlsx-html:parrafos-filas-y-notas`
- `leer-docx-xlsx-html:fragmentos-de-docx-con-su-localizador`
- `leer-docx-xlsx-html:celdas-con-hoja-y-coordenada`
- `leer-docx-xlsx-html:formula-sin-valor-calculado`
- `leer-docx-xlsx-html:preguntas-del-cuestionario`
- `leer-docx-xlsx-html:localizador-y-calidad-en-los-tres-formatos`
- `leer-docx-xlsx-html:requisito-extraido-de-un-docx`
- `leer-docx-xlsx-html:formatos-en-el-repositorio-de-la-empresa`
- `leer-docx-xlsx-html:firma-que-no-coincide-en-un-docx`
- `leer-docx-xlsx-html:html-rechazado-en-el-repositorio`

Unitarias (dev): unidades de DOCX y HTML en el corte de 3.000 caracteres; tramos de 200 filas de XLSX; reconocimiento
del numeral de una pregunta. Las pruebas de `leer-pdf` siguen en verde sin tocarlas.

Integración (G2, dev): los dos orígenes contra MariaDB, S3, la cola y el índice. Comprobación local (ingeniero): fila
`S2-03-formatos`.

## Contact set

- `backend/src/secopilot/lectores/**`
- `backend/src/secopilot/dominio/**`
- `backend/src/secopilot/servicios/**`
- `backend/src/secopilot/persistencia/**`
- `backend/src/secopilot/contrato/**`
- `backend/src/secopilot/api/**`
- `backend/src/secopilot/harness/comprobaciones_locales.py`
- `backend/alembic/versions/**`
- `backend/openapi.json`
- `backend/pyproject.toml`
- `backend/uv.lock`
- `backend/tests/fabricas/**`
- `backend/tests/integracion/**`
- `prompts/umbrales.yaml`

## Contracts changed

- `Bloque`: campos `localizador` y `seccion`; `caja` opcional
- `Requisito`: campo `localizador`
- `Documento`: campo `formato`
- `TipoBloque`: valores `nota`, `celda`, `formula_sin_valor`, `pregunta` y `encabezado`
- POST /api/v1/licitaciones/{licitacion_id}/documentos y POST /api/v1/repositorio/documentos: formatos `docx`, `xlsx`
  (y `html` solo en la licitación)

## Desviaciones

Ninguna todavía. El PR de la historia anota aquí lo que se aparte de `## Public interface` (L3).
