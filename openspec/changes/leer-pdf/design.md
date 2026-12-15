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
