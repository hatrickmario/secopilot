# Proposal: encabezados-entre-paginas

Issue: [EBI-160](https://linear.app/ebis-lab/issue/EBI-160) · Sprint 2. Origen: revisión de MJ de las tablas del pliego de la
demo (29-dic), hallazgos 36, 44, 45 y 46 de `backlog/sprints/S2-findings.md`. Amplía `normalizar-tablas` (EBI-135) y va
después de `fondos-y-texto-superpuesto` (EBI-159).

## Why

El modelo recibe cada celda como `encabezado: valor`, y en el pliego de la demo algunas llegan sin su rótulo o con uno
ajeno: un encabezado solo al final de una página no pasa a sus filas (p. 25 y 26), una tabla independiente hereda el de
la página anterior (p. 27), al menos ocho filas quedan cortadas por un salto de página, y el título de una tabla se une a
los rótulos de sus columnas (p. 4).

## What Changes

- `lectores/tablas.py` y `lectores/pdf.py`:
  - un encabezado solo al final de una página pasa a la tabla que sigue;
  - una tabla hereda el encabezado solo si continúa a la de la página anterior;
  - la continuación de una fila cortada lleva los rótulos de sus columnas;
  - el título que abarca toda la tabla queda aparte de los rótulos;
  - cada valor lleva el rótulo que tiene encima, aunque las líneas verticales no coincidan.
- El título es un bloque `encabezado` con el localizador `p. N, tabla T, título`.
- No cambian el prompt ni la persistencia.

## Out of scope

- Unir en un registro una fila cortada entre dos páginas: el requisito cita una página, y la extracción va por página.
- Dejar de repetir un rótulo combinado (`ACUERDO COMERCIAL`): es lo que pide `normalizar-tablas`.
- Leer el presupuesto de la tabla de disponibilidad presupuestal.

## HITL y rutas protegidas

**HITL-4:** toca `lectores/**`. El PR lleva `## Evaluación local` con `S1-06-extraccion` frente a la medición de EBI-159. No
se espera `make grabar`: si alguna petición grabada cambia, el dev para y lo anota.
