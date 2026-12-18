# ADR-005 — Selección de lectores de PDF, DOCX, XLSX y HTML

**Estado** aceptado para el MVP · **Fecha de revisión** 2026-12-03 · **Revisión** 2026-12-18 (close del Sprint 1): dependencias transitivas de pdfplumber

## Contexto

SECOPilot necesita leer documentos de licitaciones y empresas para citar requisitos y localizar evidencias. Un carácter alterado en un número de contrato, una fecha asociada a la fila equivocada o una condición desvinculada de su numeral pueden cambiar la interpretación del documento.

## Criterios de decisión

1. **Opensource.** El lector debe ser de código abierto.
2. **Fidelidad.** Se comprueba que cada dato se recupere correctamente, conserve su relación con los demás datos y se pueda localizar en el original.
3. **Tiempo de lectura.** Desempata cuando dos configuraciones ofrecen la misma fidelidad. Los tiempos se comparan dentro de cada formato.

La comparación de DOCX, XLSX y HTML cubre contenido y estructura digital. Las imágenes incrustadas y los gráficos requieren una evaluación visual específica.

## PDF

### Selección y ventajas

Se selecciona **pdfplumber 0.11.11** (MIT) para extraer texto, tablas y coordenadas de elementos gráficos por página. La configuración probada detecta bordes con tolerancias de alineación, unión e intersección de un punto. Al reconstruir una fila se descartan las posiciones ya cubiertas por otra celda combinada y se conservan las celdas genuinamente vacías. Para tablas sin bordes, se probó una detección por alineación de texto con al menos tres columnas y tres filas con valores alineados. [Licencia de pdfplumber](https://github.com/jsvine/pdfplumber/blob/stable/LICENSE.txt) · [Configuración de tablas](https://github.com/jsvine/pdfplumber#table-extraction-settings)

PyMuPDF había recuperado 10 de 10 filas en la comparación anterior. Su edición de código abierto usa AGPLv3. El requisito de operar SECOPilot con el código de la aplicación privado motivó la reevaluación con licencias permisivas. [Licencias de PyMuPDF](https://pymupdf.io/licensing)

### Resultados

Se comprobaron citas, campos, caracteres especiales, columnas, tablas, gráficos y señales de OCR con PDF de prueba y casos controlados. Las configuraciones de texto conservaron las cuatro citas, los ocho campos, los dos datos adicionales y los caracteres especiales de referencia.

| Alternativa | Licencia | Filas correctas | Rótulos y regiones | Detección de OCR | Mediana de lectura de texto |
| --- | --- | ---: | ---: | ---: | ---: |
| **pdfplumber 0.11.11 con los ajustes seleccionados** | MIT | **16/16** | 4/4 | 16/17 | 12,32 s |
| pypdfium2 5.15.2 | Apache 2.0 y BSD de tres cláusulas | Sin verificar | 4/4 | 16/17 | **0,27 s** |
| pypdf 7.1.1 estándar y modo layout | BSD de tres cláusulas | Sin verificar | 2/4, dos sin verificar | 14/17 | 4,52 s y 8,25 s |
| Camelot 2.2.0, modo híbrido | MIT | 13/16 | — | — | — |

La cuadrícula básica de pdfplumber coincidió con 8 de 10 filas de la primera muestra. Las otras dos fechas aparecían separadas por posiciones de celdas combinadas. Con la normalización por coordenadas y la detección por alineación de texto, recuperó las diez filas originales y las seis adicionales. También identificó correctamente tres páginas de control sin tablas.

En pypdf, «Sin verificar» indica que la versión probada carece de una función nativa para extraer filas y celdas. Se probó `extract_text()` en los modos estándar y `layout`. Verificar tablas habría requerido añadir lógica propia para reconstruirlas. En pypdfium2 también quedó sin comprobar la asociación entre celdas. Los tiempos se midieron en tres lecturas de 96 páginas digitales en memoria. Camelot se probó en cuatro modos y el híbrido obtuvo su mejor resultado. [Extracción de texto en pypdf](https://pypdf.readthedocs.io/en/latest/user/extract-text.html) · [Licencia de pypdf](https://github.com/py-pdf/pypdf/blob/main/LICENSE) · [Licencias de pypdfium2 y PDFium](https://pypdfium2.readthedocs.io/en/stable/readme.html#licensing) · [Licencia de Camelot](https://github.com/camelot-dev/camelot/blob/master/LICENSE) · [Modos de Camelot](https://camelot-py.readthedocs.io/en/latest/user/how-it-works.html)

**Dependencias transitivas (close del Sprint 1, #66).** pdfplumber trae en `uv.lock` estas dependencias, todas con licencia permisiva según su metadato instalado. Los ingenieros las aceptaron el 16-dic:

| Paquete | Versión | Licencia |
|---|---|---|
| pdfminer.six | 20260107 | MIT |
| pypdfium2 (incluye PDFium) | 5.15.2 | BSD-3-Clause, Apache-2.0 y las de sus dependencias |
| pillow | 13.0.0 | MIT-CMU |
| cryptography | 51.0.1 | Apache-2.0 o BSD-3-Clause |
| cffi | 2.1.1 | MIT-0 |
| pycparser | 3.12 | BSD-3-Clause |
| charset-normalizer | 3.5.3 | MIT |

Ninguna es copyleft, así que se mantiene el criterio que descartó PyMuPDF. Un cambio de versión de `pdfplumber` en `uv.lock` es HITL-4 (perfil de la factory) y debe revisar de nuevo esta tabla.

### Localización y límites

Se conserva la página y las coordenadas de cada hallazgo. La lectura de página completa mezcló el orden en dos casos con columnas paralelas. Leer las regiones seleccionadas por separado recuperó el orden en ambos. Los escaneos necesitan OCR. La detección de páginas para OCR falló en un caso con una capa de texto degradada, por lo que una página con texto extraíble todavía puede requerir revisión.

## DOCX

### Selección y ventajas

Se selecciona **python-docx 1.2.0** (MIT), complementado con la lectura puntual de notas al pie desde el XML de Word. Esta configuración conserva el orden de párrafos y tablas, celdas combinadas, tablas anidadas, encabezados, pies y enlaces. Cada nota se localiza por el identificador de su referencia. [Documentación de python-docx](https://python-docx.readthedocs.io/en/latest/api/document.html) · [Licencia de python-docx](https://github.com/python-openxml/python-docx/blob/master/LICENSE)

### Resultados

| Configuración | Comprobaciones correctas | Tiempo mediano |
| --- | ---: | ---: |
| **python-docx 1.2.0 + notas al pie por XML** | **16/16** | 220 ms |
| python-docx 1.2.0 | 15/16 | 215 ms |
| docx2python 3.7.2 | 14/16 | 1.136 ms |
| Mammoth 1.13.0 | 14/16 | 724 ms |

El tiempo es la mediana de cuatro lecturas de tres documentos. python-docx conservó las tablas anidadas y los tamaños de las celdas combinadas. La lectura de notas completó la comprobación restante. En la muestra, docx2python perdió parte de la estructura de tablas complejas y Mammoth omitió el encabezado y el pie de prueba. [docx2python](https://github.com/ShayHill/docx2python) · [Mammoth](https://github.com/mwilliamson/python-mammoth)

### Localización

La cita puede identificar un párrafo, una tabla con su fila o la referencia a una nota al pie.

## XLSX

### Selección y ventajas

Se selecciona **openpyxl 3.1.5** (MIT). Permite conservar la hoja, la coordenada, el valor, el formato numérico, la expresión de la fórmula y el último valor calculado que se guardó en el archivo. El formato numérico permite interpretar ceros iniciales cuando son parte de la representación de un código. [Documentación y licencia de openpyxl](https://openpyxl.readthedocs.io/en/stable/) · [Lectura de fórmulas con openpyxl](https://openpyxl.readthedocs.io/en/stable/tutorial.html#loading-from-a-file)

### Resultados

| Configuración | Comprobaciones correctas | Tiempo mediano |
| --- | ---: | ---: |
| **openpyxl 3.1.5** | **16/16** | 357 ms |
| python-calamine 0.10.0 | 13/16 | **46 ms** |

El tiempo mide cinco lecturas de valores en una hoja de 3.000 filas y 16 columnas. python-calamine leyó más rápido. La configuración de openpyxl recuperó además las expresiones de las fórmulas y el formato que mostraba ceros iniciales. [python-calamine](https://github.com/dimastbk/python-calamine)

### Localización y límites

Se conservan la hoja y la celda. Si el archivo carece de un valor calculado para una fórmula, se registra esa ausencia junto con la expresión.

## HTML

### Selección y ventajas

Se selecciona **html5lib 1.1** (MIT) con uso directo del árbol de elementos. Permite conservar numerales, encabezados, enlaces, celdas y sus combinaciones. Aplica las reglas de HTML5 para reparar marcado incompleto. [html5lib](https://github.com/html5lib/html5lib-python) · [Licencia de html5lib](https://github.com/html5lib/html5lib-python/blob/master/LICENSE)

### Resultados

| Configuración | Comprobaciones correctas | Tiempo mediano |
| --- | ---: | ---: |
| **html5lib 1.1 directo** | **15/15** | 495 ms |
| Beautiful Soup 4.15.0 + html5lib 1.1 | **15/15** | 679 ms |
| lxml.html 6.2.1 directo | 14/15 | **176 ms** |
| Beautiful Soup 4.15.0 + lxml 6.2.1 | 14/15 | 315 ms |
| Beautiful Soup 4.15.0 + html.parser | 13/15 | 407 ms |

El tiempo mide tres lecturas de tres cuestionarios guardados. Todas las configuraciones localizaron sus 65 preguntas. html5lib conservó las filas con celdas sin cerrar y ubicó correctamente un párrafo mal colocado dentro de una tabla. El uso directo de html5lib empató en fidelidad con Beautiful Soup y empleó menos tiempo. [Comportamiento de los analizadores HTML](https://www.crummy.com/software/BeautifulSoup/bs4/doc/#differences-between-parsers) · [Licencia de lxml](https://lxml.de/index.html#license)

### Localización

Se conserva el identificador de la pregunta o el encabezado de sección.
