# Proposal: valorar-requisitos

Issue: [EBI-132](https://linear.app/ebis-lab/issue/EBI-132) · S1-11b · Sprint 1 (mitad «b» de S1-11, decisión P4).
Flujo: [`docs/workflows/tender-management.md`, «Postulación de empresa», paso 4](../../../docs/workflows/tender-management.md#postulación-de-empresa).
Toca `ai_sensitive_paths` (`prompts/**`, `ia/**`): necesita HITL-4 y una grabación nueva.

## Why

Es el núcleo del esqueleto: el estado citado de dos requisitos, uno de bajo riesgo (existencia y representación
legal) y el juicio que más ofertas tumba (si el objeto de un contrato de experiencia está relacionado con el del
proceso) (FR-11, FR-13, FR-14).

## What Changes

- `Valorador` con el modelo sobre la etapa `valoracion` de S1-11a.
- Recuperación de ADR-003 §2.2 limitada a los documentos vinculados al requisito: híbrida con 30 candidatos por rama,
  peso denso 0,2, reranker bge-reranker-v2-m3 (`Reordenador`, con implementación determinista para las pruebas) y 6
  fragmentos de la empresa; 3 del proceso (bloque citado y vecinos).
- Prompt y esquema de valoración en `prompts/valoracion/`, con confianza de 0 a 1 sin calibrar.
- Verificación de citas por subcadena y política en código que decide el estado; la experiencia no pasa de
  «Incierto» y guarda el juicio del objeto como subcondición.

## Out of scope

- Reglas deterministas y suma de la experiencia (S5-02, S5-03). Confianza calibrada (S7-04). «Reintentar pendientes».
