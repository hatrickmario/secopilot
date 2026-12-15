# Proposal: validar-requisitos

Issue: [EBI-72](https://linear.app/ebis-lab/issue/EBI-72) · S1-07 · Sprint 1. Flujo:
[`docs/workflows/tender-management.md`, «Validar requisitos antes de publicar», pasos 1 y 2](../../../docs/workflows/tender-management.md#validar-requisitos-antes-de-publicar)
(la sección se añade al issue por B6). Toca `ai_sensitive_paths`: necesita HITL-4 y una grabación nueva.

## Why

D23 y FR-30: después de la extracción, un agente comprueba si la fuente respalda cada requisito, para que la
revisión humana se concentre en lo dudoso.

## What Changes

- Prompt y esquema de validación en `prompts/validacion/`: recibe los campos de la propuesta y el fragmento citado y
  responde si lo respalda, con su motivo.
- Etapa `validacion`: un trabajo por requisito, después de la `extraccion` de su documento (ADR-008 §3.7).
- Regla de estado en `dominio`: solo un «respalda» válido da `validado_automaticamente`; cualquier duda o fallo da
  `pendiente_revision`.
- Estado de revisión y motivo en `Requisito`; `GET …/requisitos/{requisito_id}`; filtro por estado de revisión.
- Recuento por estado de revisión en el registro de la ejecución.

## Out of scope

- Comprobar umbrales, fechas y subsanabilidad, y medir los aciertos del agente (S3-04). Reintentar lecturas (S2-08).
