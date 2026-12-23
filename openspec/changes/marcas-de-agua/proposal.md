# Proposal: marcas-de-agua

Issue: [EBI-140](https://linear.app/ebis-lab/issue/EBI-140) · Sprint 2. Origen: Gate 2 del
[PR 79](https://github.com/hatrickmario/secopilot/pull/79#issuecomment-7789044867), punto 10, y fila 14 de
`backlog/sprints/S1-findings.md`.

## Why

Una marca de agua en diagonal («BORRADOR», «COPIA») mete letras sueltas en las líneas y celdas que cruza
(`numAero`, `lineaO`). La cita se compara con el texto del lector, así que un requisito de esa línea puede quedar sin
verificar o verificarse con una letra de más, y el documento no lo avisa (FR-05, H1).

## What Changes

- El lector de PDF (`lectores/pdf.py`) separa el texto en diagonal del resto de la página: sus letras no entran en
  las líneas ni en las celdas, y se conserva en bloques propios de tipo `marca_agua`.
- Una página sin texto en diagonal se lee exactamente igual que hoy. Un texto apenas inclinado, como el de un escaneo
  torcido, se sigue leyendo como texto normal.
- La extracción no envía al modelo los bloques `marca_agua` (no cambia lo que recibe en páginas sin marca).

## Out of scope

- Marcas de agua que son imagen: no afectan al texto nativo; las del OCR son de S2-04.
- Medir las marcas en los demás pliegos del dataset: se informa en la evaluación local si aparecen.

## HITL y rutas protegidas

**HITL-4:** toca `lectores/**`. El PR lleva `## Evaluación local` con `S1-06-extraccion` sin regresión frente al
16-dic (el pliego de la demo no tiene marcas, así que el resultado debe ser idéntico). No toca rutas protegidas.
