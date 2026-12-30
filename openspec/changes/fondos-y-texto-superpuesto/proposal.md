# Proposal: fondos-y-texto-superpuesto

Issue: [EBI-159](https://linear.app/ebis-lab/issue/EBI-159) · Sprint 2. Origen: revisión de MJ de las tablas del pliego de la
demo (29-dic), hallazgos 43 y 47 de `backlog/sprints/S2-findings.md`. Amplía `normalizar-tablas` (EBI-135).

## Why

El lector de PDF toma como tabla subtítulos y párrafos: MJ lo confirmó en ocho tablas del pliego de la demo, y en 136 de
sus 187 tablas ninguna fila tiene más de una celda con texto. El párrafo se parte en una fila por renglón y el subtítulo
queda como encabezado de las secciones siguientes. Además, dos textos dibujados uno encima de otro se mezclan letra a
letra: un importe se leyó con un cero de más y varios números de fila quedaron dentro del texto de al lado. Una cita así
se da por verificada, porque se compara con el texto del lector, pero no es fiel al pliego (FR-07).

Los dos fallos se reproducen con PDF sintéticos: un fondo blanco detrás de cada renglón y un texto dibujado encima de
otro. En el pliego real, la causa se confirma antes de implementar (`tasks.md`, 1.1).

## What Changes

- `lectores/pdf.py`: un relleno invisible no es un borde de tabla.
- Un recuadro en el que ninguna fila tiene más de una celda con texto se lee como texto, no como tabla.
- El texto superpuesto se lee por trazos: cada uno sale entero, y un carácter repetido encima de sí mismo sale una vez.
- No cambian los contratos, el prompt ni la persistencia. Los documentos ya leídos conservan su lectura hasta que se
  vuelvan a leer (EBI-156).

## Out of scope

- Encabezados y filas entre páginas, títulos y valores desalineados (EBI-160, `encabezados-entre-paginas`).
- Tablas sin bordes en texto nativo (ADR-005 §21) y tablas del OCR.

## HITL y rutas protegidas

**HITL-4:** toca `lectores/**`. El PR lleva `## Evaluación local` con `S1-06-extraccion` frente a la medición del 29-dic.
Ninguna grabación sale de una página con tabla, así que no se espera `make grabar`: si alguna petición grabada cambia, el
dev para y lo anota.
