# Proposal: tabla-requisitos-completa

Issue: [EBI-154](https://linear.app/ebis-lab/issue/EBI-154) · Sprint 2 (lote 2, #2). Flujo:
[`docs/workflows/tender-management.md`, «Validar requisitos antes de publicar»](../../../docs/workflows/tender-management.md#validar-requisitos-antes-de-publicar).

## Why

`listarRequisitos` pide `limite=200` sin desplazamiento y la pantalla ignora `total`. El 18-dic, CO1.NTC.8064830 tenía
251 requisitos y la tabla mostraba 200, sin aviso. «Confirmar pendientes» actúa en el servidor sobre todos los
pendientes, también los que no se ven: administración puede confirmar requisitos que nunca vio (FR-20, FR-30).

## What Changes

- La interfaz carga todas las páginas de `GET …/requisitos` (200 por página, con `desplazamiento`) hasta llegar a
  `total`, y muestra «N de total» encima de la tabla.
- El filtro «Solo pendientes» pasa a un selector «Estado de revisión» (todos o uno de los cuatro estados), con el mismo
  recuento.
- Botón «Confirmar» por propuesta pendiente: la API (`PATCH …/requisitos/{r}` con `accion` `confirmar`) y la spec de
  `publicar-licitacion` ya lo tienen; faltaba en la interfaz (lo propone el issue; lo añade el planning).
- Criterio de MJ (18-dic): **pantalla = API = base de datos**.
  - El e2e de navegador comprueba que las filas de la tabla coinciden con el `total` de la API, sin filtro y por cada
    estado.
  - El e2e de API comprueba que el `total` por estado coincide con el recuento de la base de datos.
  - Los dos usan un borrador sembrado con 250 requisitos (P10).
- `backend/tests/e2e/sembrado.py`: siembra en la base de datos (y en S3 cuando haga falta) los borradores de las
  pruebas e2e, sin modelo ni OCR. Lo crea esta historia; S2-09 lo amplía (S2-plan §4.9).

## Out of scope

- Paginación en el servidor con otra forma, filtros por tipo o categoría y el visor de fuente (S3-07).
- Cambiar la API: `limite ≤ 200` y `desplazamiento` ya existen.
