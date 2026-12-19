# Proposal: valoracion-extraccion-real

Issue: [EBI-145](https://linear.app/ebis-lab/issue/EBI-145) · Sprint 2 · lote 1, #3 (`backlog/sprints/S2-plan.md` §5.1).
Hallazgo 39 de `S1-findings.md`. Flujo: [`docs/workflows/tender-management.md`, «Flujo de empresa»](../../../docs/workflows/tender-management.md#flujo-de-empresa).

## Why

La grabación de la valoración (`backend/tests/grabaciones/valoracion/`) se hizo en la aceptación de S1-11b con la
extracción **simulada**, que pone `documental` al requisito de existencia. La extracción real grabada le pone
`juridica`, así que en G3 de empresa la petición de valoración de ese requisito no tiene grabación. El requisito
queda `no_analizado` con la causa `modelo:grabacion_faltante`, y `test_flujo_empresa.py` lo admite con un
`TODO(HITL-4)`. MJ aprobó el 17-dic, en la revisión del PR #96, que la aceptación de S1-11b valore con la extracción
grabada. Así `make grabar` graba las mismas peticiones que hace G3.

## What Changes

- Las pruebas de aceptación de `valorar-requisitos` con `usa_modelo` publican la licitación con la extracción y la
  validación **grabadas** (`ClienteReproductor`), no con `ClienteSimulado`.
- Un agente lanza `make grabar` para las pruebas de valoración (autorización P7 de S2-plan, solo esta historia, EBI-135
  y S2-05). Las grabaciones nuevas entran en `backend/tests/grabaciones/valoracion/`.
- G3 de empresa exige estados exactos: se quita el `TODO(HITL-4)` y la tolerancia a `grabacion_faltante` de
  `backend/tests/e2e/test_flujo_empresa.py`.

## Out of scope

- Cambiar el prompt de valoración o el valorador (`ia/**`): no se toca.
- Grabar otras etapas: la extracción y la validación ya tienen grabación.

**Rutas protegidas:** toca `backend/tests/grabaciones/**` (HITL-3). El PR lleva `hitl-approved`, y lo revisa Fabián
(P8). No toca `ai_sensitive_paths`, así que no necesita `## Evaluación local`.
