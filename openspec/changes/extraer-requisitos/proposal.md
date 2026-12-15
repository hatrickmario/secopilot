# Proposal: extraer-requisitos

Issue: [EBI-69](https://linear.app/ebis-lab/issue/EBI-69) · S1-06 · Sprint 1. Flujo:
[`docs/workflows/tender-management.md`, «Validar requisitos antes de publicar»](../../../docs/workflows/tender-management.md#validar-requisitos-antes-de-publicar).
Toca `ai_sensitive_paths` (`prompts/**`, `ia/**`): necesita HITL-4 y una grabación nueva.

## Why

El valor del producto empieza por extraer lo que el pliego exige, con texto literal y cita verificada (FR-07,
FR-08). El spike S0-06 fijó el modelo y el esquema.

## What Changes

- Prompt y esquema de extracción versionados en `prompts/extraccion/` (esquema del spike S0-06, sin `umbral`, que
  llega en S3-02).
- Etapa `extraccion` en la cola: un trabajo por documento, después de su `lectura`. Tabla `requisitos` (migración).
- Verificación de la cita: el texto literal debe ser subcadena del texto de la página citada; si no, la propuesta se
  descarta y el descarte queda registrado.
- Fallo tras el reintento del cliente: trabajo `fallido` y documento `extraccion_fallida`.
- `GET /api/v1/licitaciones/{licitacion_id}/requisitos` (paginado).
- `SINT-pliego.pdf` con los dos requisitos que valora S1-11b, con su texto literal.

## Out of scope

- Umbrales, fechas y subsanabilidad (S3-02). Experiencia compuesta (S3-02). Precedencia (S2-06).
- La validación por agente (S1-07). La medida real sobre el pliego de la demo (S1-14).
