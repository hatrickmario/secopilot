# Proposal: quitar-evidencia

Issue: [EBI-142](https://linear.app/ebis-lab/issue/EBI-142) · Sprint 2 · lote 1, #4 (`backlog/sprints/S2-plan.md` §5.1).
Origen: revisión del PR #74 (S1-11a), punto 1. Flujo: [`docs/workflows/tender-management.md`, «Flujo de empresa»](../../../docs/workflows/tender-management.md#flujo-de-empresa).

## Why

`POST …/evidencias` vincula el archivo al requisito antes de leerlo (S1-10). Si la lectura falla, confirmar responde
409 `evidencias-en-proceso` para siempre: la API no deja quitar evidencias (`quitar-no-disponible`) ni reintentar la
lectura del repositorio. La postulación queda bloqueada y el error sugiere que basta con esperar.

## What Changes

- `PUT /api/v1/postulaciones/{p}/requisitos/{r}/evidencias` reemplaza la lista: una lista que omite evidencias ya
  vinculadas las quita. Deja de existir `quitar-no-disponible`. Es lo que se adelanta de S5-04 (opción A del análisis).
- Quitar solo afecta a la postulación: el documento sigue en el repositorio de la empresa.
- Confirmar responde 409 `evidencia-ilegible`, con los documentos afectados, cuando una evidencia vinculada falló al
  leerse o al indexarse, en lugar de `evidencias-en-proceso` (opción B).

## Out of scope

- El resto de S5-04: vínculos completos y recuperación dentro de lo asociado.
- `POST /repositorio/trabajos/{t}/reintentar` (alternativa complementaria del análisis).
- Confirmar con evidencias fallidas: FR-32 sigue estricto.

No toca rutas protegidas ni `ai_sensitive_paths`.
