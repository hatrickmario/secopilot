Capa 3. Lectores de documentos, `MotorOcr` y descompresión de ZIP (ADR-008 §3.15).

Todos los lectores devuelven `comun.Lectura`: unidades de extracción numeradas desde 1, con bloques que llevan texto,
tipo, localizador (FR-05), orden y, solo en PDF, caja. `LecturaFallida` lleva la causa.

- `comun.py`: el modelo común, el corte en unidades de unos 3.000 caracteres (un bloque no se parte) y los topes contra
  archivos hostiles: 200 MB descomprimidos y 5.000 entradas en DOCX y XLSX, sin DTD en las partes que python-docx u
  openpyxl pueden analizar (un SVG o un `altChunk` HTML enlazados solo como tales pueden traerlo); 100.000 bloques,
  1 millón de caracteres por bloque y 20 millones por documento.
- `registros_zip.py`: cuenta los registros de un ZIP antes de abrirlo; lo usan `comun.py` y `servicios/zip.py`.
- `docx.py`: `leer_docx` con python-docx 1.2.0: párrafos (`párrafo N`; los títulos son `encabezado`), filas
  (`tabla T, fila F`) y notas al pie (`nota N`), leídas de `word/footnotes.xml`. Texto vigente: sin lo borrado con control
  de cambios. Una celda que continúa una combinada en vertical y está vacía repite el texto del origen. Sin notas al
  final, encabezados ni pies de página.
- `xlsx.py`: `leer_xlsx` con openpyxl 3.1.5: un bloque por celda (`Hoja1!B3`, `'Hoja 1'!B3`), también de hojas ocultas; una
  fórmula sin valor calculado es `formula_sin_valor`. Unidad por hoja, en tramos de 200 filas con contenido. Topes,
  contados antes de abrir el libro y sin construir el árbol: 200 hojas, ninguna parte repetida, 2.000.000 de celdas y
  10.000.000 de elementos por libro, y 16.384 celdas por fila; las fórmulas leídas suman como mucho el texto del
  documento.
- `html.py`: `leer_html_proceso` con html5lib 1.1: preguntas del cuestionario (`pregunta 3.2`, con su `seccion`),
  encabezados y texto. Unidad por sección. Una fila con `h1` a `h4`, o con lista o tabla y sin numeral, es
  maquetación. Los comentarios se descartan. Topes: 20 MB, 500 elementos anidados, 200.000 elementos, 1.000.000 de
  atributos creados y 20.000 millones de caracteres vueltos a copiar al construir el árbol.
- `pdf.py`: `leer_pdf(contenido)` con pdfplumber 0.11.11 (ADR-005). Cada página es una unidad (localizador `p. N`), con sus
  bloques (una línea de texto o una fila de tabla con bordes), cada uno con caja y orden; una página sin caracteres imprimibles
  `requiere_ocr` y no tiene bloques. El texto en diagonal (15 a 75 grados) no entra en líneas ni celdas: sale en bloques
  `marca_agua` al final de la página, y no cuenta como texto para `requiere_ocr`. `LecturaFallida` lleva la causa `lectura:pdf_ilegible` o `lectura:pdf_cifrado`.
  El texto girado se lee en su dirección y cada párrafo va entero; las filas de una tabla son las de la página tal como se
  ve, y las cajas, las de la página sin girar.
- `tablas.py`: `normalizar_tabla`, igual para el PDF y el HTML del OCR: título, encabezado, un registro por fila y sus
  pares.
- `bordes.py`: qué bordes forman una tabla (un fondo que no se ve no lo es) y qué trazos se ven.
- `huecos.py`: el texto de una tabla que no queda en ninguna de sus celdas.
- `trazos.py`: el texto superpuesto, leído entero y uno detrás de otro.
- `continuacion.py`: cuándo una tabla continúa a la de la página anterior y qué rótulo tiene encima cada valor.
