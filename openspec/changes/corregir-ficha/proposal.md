# Proposal: corregir-ficha

Issue: [EBI-81](https://linear.app/ebis-lab/issue/EBI-81) · S2-07 · Sprint 2 · lote 1, #7 (`backlog/sprints/S2-plan.md`
§4.7 y §5.1). Flujo: [`docs/workflows/tender-management.md`, «Crear la licitación», pasos 1 a 3](../../../docs/workflows/tender-management.md).

## Why

FR-28: en el borrador, administración puede corroborar y corregir la fecha de cierre y el presupuesto oficial con el
expediente. El presupuesto hace falta para los umbrales expresados como porcentaje de él, y la fecha de cierre es la
fecha de referencia de las vigencias (PRD §5.3). S1-03 dejó la ficha con lo que informa SECOP II; esta historia la
hace corregible sin perder el valor de la fuente.

## What Changes

- `PATCH /api/v1/licitaciones/{licitacion_id}` (administración, ADR-008 §3.5) con `fecha_cierre` y
  `presupuesto_oficial`. Guarda el valor del usuario y conserva el de la fuente.
- `Licitacion` devuelve los dos datos como `ValorCorregible = {sistema, usuario, efectivo}` (S2-plan §4.7). `sistema`
  es el de SECOP II y `efectivo` el del usuario si lo hay. `LicitacionResumen.fecha_cierre` pasa a ser el efectivo.
- Precisión: el presupuesto se guarda como decimal exacto y la fecha con su instante y su desfase horario.
- En una licitación publicada la ficha no se puede corregir (409 `licitacion-publicada`). La escritura usa
  `escribir_en_borrador` (EBI-141).

## Out of scope

- Extraer la fecha o el presupuesto del pliego con el modelo.
- Usarlos en reglas (S5-02).
- Marcar categorías desactualizadas al cambiarlos (S7-03).
- La interfaz (S2-09).

No toca rutas protegidas ni `ai_sensitive_paths`.
