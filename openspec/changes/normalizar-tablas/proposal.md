# Proposal: normalizar-tablas

Issue: [EBI-135](https://linear.app/ebis-lab/issue/EBI-135) · Sprint 2. Recibe además los criterios de «Tablas» de
[EBI-48](https://linear.app/ebis-lab/issue/EBI-48) (S2-04), por la división P9 de `backlog/sprints/S2-plan.md`. Origen:
evaluación local de S1-06 (16-dic, MJ), filas 2 y 7 de `backlog/sprints/S1-findings.md`, y la revisión de S0-05 por el
autor (13-dic).

## Why

La extracción recibe las filas de una tabla sin saber qué encabezado corresponde a cada celda: el modelo no ve a qué
indicador corresponde cada cifra. En el pliego de la demo, la matriz de riesgos (páginas 54 y 55) dejó columnas vacías,
encabezados partidos y una página sin encabezado, y en la página 35 el número de fila se mezcló con el texto de una
celda. El autor decidió estandarizar el tratamiento de tablas en el Sprint 2, igual para el texto nativo y el OCR.

## What Changes

- `lectores/tablas.py`: `normalizar_tabla`, común al texto nativo (`pdf.py`) y a las tablas que devuelve el OCR en HTML.
  Quita columnas vacías, une encabezados partidos, reconoce el encabezado arriba, abajo, a la izquierda o a la derecha
  (un registro por fila), hereda el encabezado de la página anterior en una tabla que continúa y separa el número de
  fila de la celda de al lado.
- Cada fila de tabla es un bloque `fila_tabla` con `texto` (el literal de sus celdas) y `texto_extraccion` (pares
  `encabezado: valor`), que es lo que recibe el modelo. La cita se verifica contra `texto` y, si no aparece, contra los
  pares; el requisito guarda siempre el literal.
- Una tabla entera girada en una hoja sin `/Rotate` queda con un registro por fila; las tablas que solo llevan las
  celdas en vertical siguen como están.
- Una tabla cuya estructura no se recupera no se adivina: la página lleva `tabla_sin_estructura` y la marca «Lectura
  deficiente» de S2-04c.
- El prompt de extracción no cambia, ni su versión (P24): solo cambia el contenido de las filas en la petición.
- Se regraban las pruebas cuyas peticiones cambian y su cascada (`make grabar` por la sesión del run, P7).
- La rutina de la fila `S2-04-ocr` añade las comprobaciones de tipo celda y de tipo identificador, y la normalización
  de tildes en las comparaciones.

## Out of scope

- Tablas sin bordes en texto nativo (ADR-005 §21: salen como líneas de texto).
- Gráficos. Cambiar de motor de OCR: Tesseract no sirve como respaldo para tablas (S0-05).
- La métrica de celdas del harness (S2-10).

## HITL y rutas protegidas

**HITL-4:** toca `lectores/**` y lo que recibe el modelo. El PR lleva `## Evaluación local` con
`S1-06-extraccion` frente a la línea base del 16-dic y la fila `S2-04-ocr` con las comprobaciones de celda. Cambia
`backend/tests/grabaciones/**` (ruta protegida, `make grabar` por la sesión del run con la autorización P7): el PR lleva
`hitl-approved`.
