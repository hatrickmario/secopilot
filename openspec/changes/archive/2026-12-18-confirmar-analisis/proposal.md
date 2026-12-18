# Proposal: confirmar-analisis

Issue: [EBI-98](https://linear.app/ebis-lab/issue/EBI-98) · S1-11a · Sprint 1 (mitad «a» de S1-11, decisión P4).
Flujo: [`docs/workflows/tender-management.md`, «Postulación de empresa», pasos 3 y 4](../../../docs/workflows/tender-management.md#postulación-de-empresa).

## Why

«Confirmar e iniciar análisis» fija los requisitos y las evidencias de la postulación y pide el análisis (FR-32). Las
reglas que no necesitan modelo («Sin evidencia» y «No analizado») son código y se prueban sin grabaciones.

## What Changes

- `POST /api/v1/postulaciones/{postulacion_id}/confirmar` → 202 con el identificador de ejecución; la postulación
  pasa a `enviada` y queda en solo lectura.
- Ámbito `postulacion` en la cola con la etapa `valoracion`: un trabajo por requisito. Tabla `resultados` (migración).
- Política de estado en `dominio`: sin evidencias, «Sin evidencia» sin llamar al modelo; valoración fallida, «No
  analizado». La valoración con el modelo la registra S1-11b sobre esta etapa.
- `GET /api/v1/postulaciones/{postulacion_id}/resultados`.

## Out of scope

- Valorar con el modelo, recuperar evidencias y verificar citas (S1-11b). Reglas deterministas y suma de la
  experiencia (S5-02, S5-03). «Reintentar pendientes» (S5-07).
