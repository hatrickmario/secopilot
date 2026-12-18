# Proposal: borrador-desde-secop

Issue: [EBI-43](https://linear.app/ebis-lab/issue/EBI-43) · S1-03 · Sprint 1. Flujo:
[`docs/workflows/tender-management.md`, «Crear una licitación», pasos 1 y 2](../../../docs/workflows/tender-management.md#crear-una-licitación).

## Why

Primer paso del flujo de administración: escribir el código del proceso, ver la ficha oficial de SECOP II y crear
un borrador privado de la licitación (FR-01, FR-28). El spike S0-07 fijó cómo se localiza el proceso.

## What Changes

- `ClienteSecop` con dos formas, real y reproductor, elegidas con `SECOPILOT_CLIENTE_SECOP` (diseño común).
- `GET /api/v1/secop/procesos?codigo=`: fichas que devuelve la fuente para ese código.
- `POST /api/v1/licitaciones` (código y ficha elegida), `GET /api/v1/licitaciones` y
  `GET /api/v1/licitaciones/{licitacion_id}`; tabla `licitaciones` (migración) con los siete datos de FR-28.
- Una sola licitación por código; un borrador no existe para una empresa.

## Out of scope

- Corregir la fecha de cierre y el presupuesto (S2-07). Adjuntar documentos (S1-04). Descargar documentos de
  SECOP II. Borrar licitaciones. La consulta real se comprueba en la demo, no en las pruebas.
