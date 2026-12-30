## 1. Tareas

- [ ] 1.1 Antes del rojo: contrastar este `design.md` con el diagnóstico de EBI-159 (páginas 4 y 25 a 30). Si no encaja, se
  para y se corrige el design
- [ ] 1.2 `lectores/pdf.py`: continuación por posición de columnas y sin texto en medio
- [ ] 1.3 Encabezado solo al final de una página y filas cortadas
- [ ] 1.4 `lectores/tablas.py`: título aparte, en PDF y en el HTML del OCR
- [ ] 1.5 Rótulo por la celda que cada valor tiene encima
- [ ] 1.6 Fábrica `tabla_entre_paginas_sint`; regenerar `backend/openapi.json` si cambia la descripción del localizador
- [ ] 1.7 PR con `## Evaluación local`: `S1-06-extraccion` frente a la medición de EBI-159, y las páginas 4, 18, 19, 25 a 30 y 32
  revisadas a mano

## 2. Lista de pruebas

Aceptación en `backend/tests/aceptacion/test_encabezados_entre_paginas.py`, con `@pytest.mark.fr("FR-05")` y
`@pytest.mark.scenario`. Todos los PDF son sintéticos.

- `encabezados-entre-paginas:encabezado-solo-al-final-de-la-pagina`
- `encabezados-entre-paginas:tabla-independiente-en-la-pagina-siguiente`
- `encabezados-entre-paginas:fila-cortada-por-el-salto-de-pagina`
- `encabezados-entre-paginas:titulo-en-una-celda-combinada`
- `encabezados-entre-paginas:fila-de-total-con-celdas-combinadas`
- `encabezados-entre-paginas:lineas-verticales-que-no-coinciden`

Unitarias (dev): cabecera y pie repetidos que no cuentan como texto en medio; una tabla de una fila que no continúa (no se
toma por encabezado de nada); un encabezado con una celda que abarca parte de las columnas; título con `colspan` en el
OCR. Las pruebas de `normalizar-tablas` siguen en verde.

## Contact set

- `backend/src/secopilot/lectores/**`
- `backend/src/secopilot/dominio/fragmentos.py`
- `backend/src/secopilot/servicios/ocr.py`
- `backend/src/secopilot/contrato/documentos.py`
- `backend/openapi.json`
- `backend/tests/fabricas/**`
- `backend/tests/unitarias/**`
- `docs/adr/ADR-008-backend-api.md`

## Contracts changed

- `Bloque`: localizador de título de tabla `p. N, tabla T, título`

## Desviaciones

Ninguna todavía. El PR de la historia anota aquí lo que se aparte de `## Public interface` (L3).
