## 1. Tareas

- [x] 1.1 `uv add` de python-docx 1.2.0, openpyxl 3.1.5 y html5lib 1.1; `uv add --group dev` de `types-openpyxl` y
  `types-html5lib`
- [x] 1.2 `lectores/comun.py` (`Lectura`, `Unidad`, `BloqueLeido`) y adaptar `leer_pdf` sin cambiar sus bloques
- [x] 1.3 `lectores/docx.py`, `lectores/xlsx.py` y `lectores/html.py`, con sus unidades y localizadores
- [x] 1.4 Migración: `bloques.localizador` (`String(255)`, relleno `p. N` en los existentes), `bloques.caja` nulable,
  `bloques.seccion` nulable, `requisitos.localizador` y `documentos.formato`
- [x] 1.5 La etapa `lectura` elige el lector por formato; la extracción guarda el localizador del requisito
- [x] 1.6 `formatos_admitidos`, `formatos_admitidos_repositorio` (sin `html`) y firmas de `docx`, `xlsx` y `html`;
  `.htm` como `html`; `subida.py` elige la lista por destino
- [x] 1.7 Campos nuevos de `Bloque`, `Requisito` y `Documento`; regenerar `backend/openapi.json`
- [x] 1.8 Fábricas `docx.py`, `xlsx.py` y `html.py` con las firmas del `design.md`
- [x] 1.9 Rutina `S2-03-formatos` en `harness/comprobaciones_locales.py`: adjunta el DOCX de CO1.NTC.8064830, el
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

Lo que se aparta o concreta `## Public interface` (L3):

- `lectores.comun.LecturaFallida` y `Caja` pasan de `pdf.py` a `comun.py`.
- Topes contra archivos hostiles (causa `…_ilegible`), no previstos: 200 MB descomprimidos, 5.000 entradas y sin DTD en
  DOCX y XLSX; 200 hojas, ninguna parte repetida, 2.000.000 de celdas y 10.000.000 de elementos XML por libro y 16.384
  celdas por fila (se cuentan una vez, antes de abrir el libro; las filas sin celdas no cuentan como celdas);
  100.000 bloques, 1.000.000 de caracteres por bloque y 20.000.000 por documento (también mientras se traducen las
  fórmulas compartidas); HTML de 20 MB, 500 elementos anidados, 200.000 elementos, 1.000.000 de atributos creados y
  20.000 millones de caracteres vueltos a copiar (texto a trozos y contenido recolocado fuera de una tabla);
  `seccion` recortada a 200 caracteres.
- El control de DTD mira las partes de DOCX y XLSX que las bibliotecas pueden analizar como XML, sin fiarse de la
  extensión ni del nombre, y rechaza una codificación XML declarada que no sea UTF-8, UTF-16, ASCII, ISO-8859-1 o
  windows-1252. Se libran las binarias (por su firma) y las que declaran solo un tipo SVG, HTML o XHTML, están
  enlazadas solo como imagen o `altChunk` (no desde el libro de un XLSX) y no tienen un nombre que openpyxl abra a
  ciegas. En cualquier otra parte solo pasa el `<!DOCTYPE svg>` sin subconjunto interno.
- DOCX: un `gridSpan` o `gridBefore` ausente, no entero o menor que 1 y 0, respectivamente, toma el valor por defecto
  (1 y 0). Una celda que continúa una combinada en vertical y tiene texto propio lo conserva.
- El recuento de registros del ZIP pasa de `servicios/zip.py` a `lectores/registros_zip.py`, para que lo usen los dos.
- HTML: una fila con lista o tabla anidada que empieza por un numeral es una pregunta con su texto propio, y lo que
  cuelga de ella se lee aparte, como en un elemento de lista. Una fila que contiene `h1` a `h4` es maquetación. Los
  comentarios no entran en el árbol.
- Fuera del Contact set: `backend/src/secopilot/ia/umbrales.py`, `frontend/src/etiquetas.ts` y
  `docs/adr/ADR-008-backend-api.md`.
- El endpoint de evidencias de una postulación también admite DOCX y XLSX.
- Se adaptó `backend/tests/unitarias/test_lector_pdf.py` a `Lectura`.
- **Pendiente de decidir:** `Cita` no lleva localizador (no está en `## Contracts changed`) y en DOCX y XLSX muestra el
  número de unidad como si fuera una página.
- XLSX: se leen las hojas ocultas; una hoja sin contenido no es una unidad; los tramos son de 200 filas con contenido;
  un booleano es `TRUE` o `FALSE`; un apóstrofo en el nombre de la hoja va doblado, como en Excel. Las hojas se recorren
  con `WorkSheetParser` de openpyxl (interno) para no rellenar hasta la dimensión que declara el archivo.
- Un documento sin texto es una unidad vacía. DOCX: no se leen las notas al final.
- Las columnas `localizador` llevan `''` por defecto (para `sembrado.py`, que no está en el Contact set) y al leer se
  deriva `p. N`.
