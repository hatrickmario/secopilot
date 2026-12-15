# Design: leer-pdf

## Context

ADR-005 (ajustes de pdfplumber), ADR-008 §3.7 (etapa `lectura`, efecto del fallo) y `docs/spikes/extraccion.md`
(tablas). Diseño común en `backlog/sprints/S1-plan.md` §4.

## Public interface

- `secopilot.lectores.pdf.leer_pdf(contenido: bytes) -> LecturaPdf`: `paginas: list[Pagina]`, cada una con
  `numero` (desde 1), `requiere_ocr: bool` y `bloques: list[Bloque]`. `Bloque`: `texto`, `pagina`,
  `caja` (`x0`, `y0`, `x1`, `y1` en puntos PDF), `tipo` (`texto` o `fila_tabla`), `orden` (en la página).
- `LecturaFallida(Exception)` con `causa`.
- `GET /api/v1/licitaciones/{licitacion_id}/documentos/{documento_id}/bloques?pagina=` (administración; empresa si
  está publicada) → `{"elementos": [Bloque], "total"}`, paginado.
- `Documento` añade los campos opcionales `paginas` y `paginas_requieren_ocr: [int]`, y `causa_fallo` cuando el
  estado es `error_lectura`.
- Fábrica: `pliego_sint(...)` admite `tabla: list[list[str]] | None` y `paginas_sin_texto: list[int]`.

## Decisions

- Una página «requiere OCR» si pdfplumber no extrae ningún carácter imprimible.
- Las filas de tabla se detectan con `find_tables()` de pdfplumber y se emiten antes que el texto que no está dentro
  de una tabla, en orden de lectura por `y0`. El texto de las celdas de una fila se une con ` | `.
- La comprobación local (68 páginas con bloques, ninguna «requiere OCR», y las filas de las páginas 18 y 19 sin
  intercalar) la ejecuta un ingeniero con `make comprobar-local`. Es además la evaluación local de HITL-4 de esta
  historia.

## Respuestas de la lectura en frío (DoR, 15-dic)

1. **Granularidad del bloque.**
   - Fuera de una tabla, un bloque es una línea de texto: palabras de `extract_words()` agrupadas por `top` con
     tolerancia de 3 pt.
   - Dentro de una tabla, un bloque es una fila.
   - Las citas pueden cruzar varias líneas: S1-06 las verifica contra el texto de la página (`extraer-requisitos`,
     respuesta 2).
2. **Orden de los bloques.** Todos los bloques de la página, mezclados, de arriba abajo por `top` (el origen está
   arriba) y, a igualdad, por `x0`. Una fila de tabla se coloca por el `top` de la fila. Esto sustituye la frase
   «se emiten antes que el texto».
3. **Ajustes de `find_tables()` (ADR-005 §21).**
   - `{"vertical_strategy": "lines", "horizontal_strategy": "lines", "snap_tolerance": 1, "join_tolerance": 1,
     "intersection_tolerance": 1}`.
   - Una celda vacía o cubierta por una combinada aparece como cadena vacía entre ` | `.
   - Las tablas sin bordes salen como líneas de texto en S1; su detección por alineación es de S2-03.
   - Si la fila de comprobación local de las páginas 18 y 19 falla con esto, el ingeniero lo anota en el PR
     (HITL-4) y no bloquea la historia.
4. **Contrato.**
   - `Bloque` = `{id: UUID, documento_id, pagina, orden, tipo: "texto" | "fila_tabla", texto, caja: [x0, top, x1,
     bottom]}`, en puntos con origen arriba a la izquierda.
   - `Documento` añade `paginas` y `paginas_requieren_ocr: [int]`.
   - Cambia `Contracts changed`.
5. **Ruta nueva.**
   - El change es la autoridad, y el PR de la historia añade la ruta a la tabla de ADR-008 §3.5 (documento vivo).
   - Un documento inexistente o de otra licitación da 404 `documento-no-encontrado`.
   - Un documento sin leer devuelve `{"elementos": [], "total": 0}`.
6. **Fábrica (la escribe el dev, ver `adjuntar-pdf`, respuesta 7).**
   - La página sin texto lleva solo una imagen PNG de texto rasterizado con Pillow, sin objetos de texto.
   - El PDF ilegible empieza por `%PDF-1.7\n` y sigue con 2 KB de bytes fijos que no forman un PDF, así que pasa la
     firma de S1-04.
   - Valores de `causa_fallo`: `lectura:pdf_ilegible` y `lectura:pdf_cifrado`.
7. **Contenedor de prueba:** `etapas={"lectura"}` (`cola-trabajos`, respuesta 5).
