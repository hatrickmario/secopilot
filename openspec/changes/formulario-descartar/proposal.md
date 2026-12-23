# Proposal: formulario-descartar

Issue: [EBI-153](https://linear.app/ebis-lab/issue/EBI-153) · Sprint 2 (lote 2, #1). Flujo:
[`docs/workflows/tender-management.md`, «Validar requisitos antes de publicar»](../../../docs/workflows/tender-management.md#validar-requisitos-antes-de-publicar).

## Why

MJ lo encontró el 18-dic con un pliego real: en el detalle de la licitación, «Descartar» abre el formulario del motivo
**después** de la tabla de propuestas. Con unas 380 propuestas queda fuera de la pantalla y parece que el botón no
hace nada (FR-09, FR-20).

## What Changes

- El formulario «Descartar requisito» se abre en la tabla, en una fila justo debajo de la propuesta que se descarta,
  y el campo «Motivo del descarte» recibe el foco.
- Solo puede haber un formulario abierto: pulsar «Descartar» en otra propuesta lo mueve a esa fila.
- «Cancelar» lo cierra y devuelve el foco al botón «Descartar» de la fila.

## Out of scope

- Paginar la tabla o mostrar más de 200 propuestas (EBI-154, `tabla-requisitos-completa`).
- Cambiar la API: `PATCH …/requisitos/{r}` con `{"accion": "descartar", "motivo"}` no cambia.
