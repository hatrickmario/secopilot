# Design: leer-docx-xlsx-html

## Context

FR-02, FR-05, ADR-005 (bibliotecas y PoC), ADR-008 §3.13 (fábricas DOCX, XLSX y HTML). Diseño común en
`backlog/sprints/S2-plan.md` §4.3 (unidad y localizador, P16), §4.4 (calidad) y §4.9 (fábricas).

## Public interface

- **Lectores.** Todos devuelven `lectores.comun.Lectura`:
  - `Lectura = {unidades: list[Unidad]}`, `Unidad = {numero: int, requiere_ocr: bool, bloques: list[BloqueLeido]}`;
  - `BloqueLeido = {texto: str, tipo: TipoBloque, localizador: str, caja: Caja | None, orden: int}`.
  - `lectores.docx.leer_docx(contenido: bytes) -> Lectura`, `lectores.xlsx.leer_xlsx(contenido: bytes) -> Lectura` y
    `lectores.html.leer_html_proceso(contenido: bytes) -> Lectura`. Lanzan `LecturaFallida` con causa
    `lectura:docx_ilegible`, `lectura:xlsx_ilegible` o `lectura:html_ilegible`.
  - `lectores.pdf.leer_pdf` se adapta a `Lectura` (cada página es una unidad y su localizador `p. N`), sin cambiar
    sus bloques.
- **`TipoBloque`** (dominio y contrato) añade `nota`, `celda`, `formula_sin_valor`, `pregunta` y `encabezado`.
- **`Bloque`** (contrato y dominio): `localizador: str` (nuevo, nunca vacío); `caja: list[float] | null` (antes
  obligatoria); `pagina` es la unidad de extracción (en PDF, la página); `seccion: str | null` (nuevo: el texto del
  encabezado de la sección, solo en los bloques `pregunta` del HTML; `null` en los demás). `BloqueLeido` lleva el
  mismo campo.
- **`Requisito`** (contrato): `localizador: str` (nuevo), el de su `bloque_id`.
- **`Documento`** (contrato): `formato: "pdf" | "docx" | "xlsx" | "html" | "zip"` (nuevo); `paginas` es el número de
  unidades.
- **Localizadores:**

  | Formato | Bloque | Localizador |
  |---|---|---|
  | PDF | cualquiera | `p. 12` |
  | DOCX | párrafo del cuerpo | `párrafo 12` (cuenta los párrafos no vacíos desde 1) |
  | DOCX | fila de tabla | `tabla 2, fila 3` (desde 1, en orden de documento) |
  | DOCX | nota al pie | `nota 4` (orden de aparición, desde 1; no el `w:id`) |
  | XLSX | celda | `Hoja1!B3`; una hoja con espacios o signos va entre comillas simples: `'Hoja 1'!B3` |
  | HTML | pregunta | `pregunta 3.2` (su numeral) |
  | HTML | encabezado o texto | el texto del encabezado de su sección, recortado a 200 caracteres; `inicio` antes del primer encabezado |

- **Umbrales.** `formatos_admitidos: [pdf, docx, xlsx, html]` (licitación) y la clave nueva
  `formatos_admitidos_repositorio: [pdf, docx, xlsx]` (repositorio de la empresa) en `prompts/umbrales.yaml`. La
  extensión `.htm` se normaliza a `html`. Un `.html` en el repositorio, suelto o dentro de un ZIP de la empresa, se
  rechaza con `formato_no_admitido`.
- **Firmas.** `docx` y `xlsx`: `PK\x03\x04` en los primeros bytes; `html`: `<html` o `<!doctype html` (sin distinguir
  mayúsculas) en cualquier punto de los primeros 1.024 bytes, de modo que se admiten antes un BOM, espacios y
  comentarios como `<!-- saved from url=… -->`.
- **Fábricas** (`backend/tests/fabricas/`, nombres `SINT-`):
  - `docx.py`: `docx_sint() -> bytes`, con párrafos, una tabla con una celda combinada en horizontal y otra en
    vertical, y tres notas al pie; constantes `FRAGMENTOS_DOCX: dict[str, list[tuple[str, str]]]`, de clase
    (`parrafo`, `fila`, `nota`) a pares (fragmento, localizador esperado).
  - `xlsx.py`: `xlsx_sint() -> bytes`, con dos hojas y una fórmula sin valor calculado; `FRAGMENTOS_XLSX`.
  - `html.py`: `pagina_proceso_sint() -> bytes`, que imita la página guardada de un proceso de SECOP II (encabezados de
    sección y el cuestionario con preguntas numeradas); `PREGUNTAS_HTML: list[tuple[str, str, str]]` (numeral, texto
    y sección).

## Decisions

- **Unidades.** En DOCX, bloques consecutivos hasta unos 3.000 caracteres, cortando entre bloques. En XLSX, una hoja
  por unidad, en tramos de 200 filas si es más larga. En HTML, una sección (cada encabezado `h1` a `h4` abre una),
  partida en tramos de unos 3.000 caracteres si es más larga. Un bloque no se parte nunca.
- **DOCX.** Se recorre el cuerpo en orden de documento (párrafos y tablas intercalados). En una tabla, python-docx
  repite la celda combinada en cada columna o fila que abarca: se toma una vez por fila (por identidad del elemento
  `tc`). Las notas al pie se leen de `word/footnotes.xml` (python-docx no las expone) y van al final del documento.
  Las filas usan el separador ` | ` del PDF.
- **XLSX.** `openpyxl.load_workbook(read_only=True, data_only=True)` y, en paralelo, sin `data_only`, para las
  fórmulas: si el valor calculado es `None` y la celda tiene fórmula, el bloque es `formula_sin_valor` con la fórmula
  como texto. Fechas en ISO 8601 y números sin formato regional.
- **HTML.** html5lib construye el árbol. Una pregunta es una fila de tabla o un elemento de lista cuyo texto empieza
  por un numeral (`^\d+(\.\d+)*[.)]?\s`). El texto fuera de preguntas va en bloques `texto` y los encabezados en
  bloques `encabezado`. Se omiten `script`, `style` y `nav`. Si la comprobación local muestra que la página real usa
  otra estructura, el dev ajusta el reconocedor y la fábrica, y lo anota en `## Desviaciones`.
- **Extracción.** No cambia la petición: recibe los textos de los bloques de una unidad. La verificación de la cita y
  la huella del requisito siguen por unidad.
- **Calidad.** La lectura de estos formatos fija la calidad de cada unidad en 1 (S2-04c).
- **Dependencias.** `uv add` de `python-docx==1.2.0`, `openpyxl==3.1.5` y `html5lib==1.1` (licencias permisivas,
  ADR-005). Las fábricas las usan también. Para mypy estricto, `uv add --group dev` de `types-openpyxl` y
  `types-html5lib` (versión con la regla de ADR-008 §3), preautorizadas. python-docx trae `py.typed`; si no lo trae,
  el dev la envuelve en un módulo de `lectores/` con `Any` explícito y lo anota en `## Desviaciones`. Nunca toca
  `backend/mypy.ini`.
- **Formato del texto.** Un número entero en XLSX se escribe sin decimales (`3.0` → `3`); los demás, con `repr` de
  Python y sin formato regional. El texto de un bloque `pregunta` incluye su numeral. Un párrafo DOCX con estilo de
  título (`Heading N` o `Título N`) es un bloque `encabezado`.

## Respuestas de la lectura en frío (DoR, 19-dic)

Responde al informe del lector en frío de EBI-47. Manda sobre lo anterior de este archivo.

1. **mypy y tipos.** `types-openpyxl` y `types-html5lib` entran como dependencias de desarrollo, preautorizadas
   (Decisions, «Dependencias»). python-docx trae tipos; si no, se envuelve con `Any` explícito. `mypy.ini` no se toca.
2. **Fila `S2-03-formatos`.** Ya corregida en el PR de planning: la rutina informa de los bloques por tipo y de que
   ninguno queda sin localizador. Los 3 fragmentos por archivo los comprueba a mano el ingeniero, que anota en el PR
   solo «3 de 3», sin texto. La fila es del PR de planning; esta historia no toca `eval/**`.
3. **Sección de las preguntas.** Campo nuevo `Bloque.seccion` (Public interface), expuesto en `GET …/bloques`. El
   tester comprueba la sección con ese campo.
4. **`formato` y `tipo_contenido`.** Se mantienen los dos. `tipo_contenido` (S2-02) dice si el documento es un
   archivo o un contenedor, y `formato`, qué lector lo lee. Son coherentes: `formato = zip` si y solo si
   `tipo_contenido = zip`.
5. **HTML en el repositorio.** Clave `formatos_admitidos_repositorio` sin `html` en `prompts/umbrales.yaml`.
   `subida.py` (EBI-147) elige la lista por destino. Escenario nuevo «HTML rechazado en el repositorio».
6. **Localizador en HTML.** `inicio` para el texto anterior al primer encabezado. El encabezado como localizador se
   recorta a 200 caracteres; la columna `bloques.localizador` es `String(255)`.
7. **Firma HTML.** En cualquier punto de los primeros 1.024 bytes, sin distinguir mayúsculas, así que se admiten
   comentarios delante. `.htm` se admite como `html`.
8. **Formato.** `nota N` es el orden de aparición. El bloque `pregunta` incluye el numeral. Los títulos de DOCX son
   `encabezado`. Las hojas con espacios van entre comillas (`'Hoja 1'!B3`), y `3.0` se escribe `3` (Decisions).
9. **«Página N» en la petición.** A propósito: así no cambian las peticiones del PDF ni sus grabaciones. El prompt
   mejor redactado para unidades llega con EBI-136 (Sprint 3).
