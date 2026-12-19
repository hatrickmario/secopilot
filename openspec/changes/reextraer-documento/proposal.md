# Proposal: reextraer-documento

Issue: [EBI-156](https://linear.app/ebis-lab/issue/EBI-156) · S2-08b · Sprint 2. Flujo:
[`docs/workflows/tender-management.md`, «Documentos y requisitos»](../../../docs/workflows/tender-management.md#documentos-y-requisitos):
«Reextraer requisitos». Diseño común en `backlog/sprints/S2-plan.md` §4.2, §4.7 y §4.8.

## Why

Administración pide otra extracción de un documento cuando faltan requisitos o hay dudas sobre ella. La reextracción
conserva las decisiones sobre los requisitos que siguen vigentes y evita duplicarlos (flujo de administración). Según
el criterio que MJ aceptó el 16-dic (revisión del PR 79, punto 3, comentario en EBI-84), reextraer **también vuelve a
leer** el documento desde su original guardado. Sin la relectura, un documento que se leyó mal sin fallar se volvería a
extraer del mismo texto malo, y subirlo otra vez da `duplicado`.

## What Changes

- `POST /api/v1/licitaciones/{l}/documentos/{d}/reextraer` (ADR-008 §3.5). Vuelve a leer el documento desde S3 y
  repite su cadena de trabajos (lectura, clasificación si está activa, extracción y validación), solo para ese
  documento.
- `documentos.revision`: un contador por documento que sube con cada reextracción y entra en la huella de sus
  trabajos, para que la cola no los dé por hechos.
- Las propuestas cuya huella no cambia conservan su fila, y con ella su `id` y sus vínculos, y su decisión, y no se
  duplican. Las que ya no aparecen se conservan, pero dejan de contar (`Requisito.en_ultima_extraccion = false`). Si el
  texto leído cambia, las propuestas afectadas tienen otra huella y quedan como nuevas.
- Mientras dura, el documento está «En procesamiento» y la licitación no se puede publicar
  (`documentos_en_proceso`).

## Out of scope

- Agregar, retirar, reemplazar y reintentar (S2-08, `operar-documentos`).
- Reextraer todos los documentos a la vez.
- Reextraer en una licitación publicada, que nunca reescribe sus requisitos (EBI-141).
- El reanálisis de las postulaciones (S7-02, S7-03).

## HITL

No es HITL-4: la relectura usa el lector que ya existe y la extracción no cambia. No toca rutas protegidas.
