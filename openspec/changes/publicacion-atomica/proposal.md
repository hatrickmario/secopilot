# Proposal: publicacion-atomica

Issue: [EBI-141](https://linear.app/ebis-lab/issue/EBI-141) · Sprint 2 · lote 1, #2 (`backlog/sprints/S2-plan.md` §4.2).
Flujo: [`docs/workflows/tender-management.md`, «Publicar la licitación»](../../../docs/workflows/tender-management.md#publicar-la-licitación).
Origen: revisión del PR #72 (S1-08), punto 3, y del PR #73, punto 5.

## Why

Publicar comprueba las condiciones y después pasa la licitación a `publicada`. Adjuntar, resolver un requisito y
confirmar los pendientes comprueban «es borrador» al empezar y escriben después, en otra transacción. Con dos sesiones
de administración a la vez, un documento o una decisión pueden quedar en una licitación ya publicada, y sus requisitos
llegarían a las empresas sin revisión. Además, una extracción que reescriba los requisitos de una publicada dejaría a
las empresas sin sus evidencias, porque `vinculos.requisito_id` no tiene clave foránea.

## What Changes

- Bloqueo optimista (opción A del análisis del PR #72): la licitación lleva `version_cambios`. Toda escritura de la API
  sobre un borrador pasa por `servicios.borrador.escribir_en_borrador`: escribe y después sube el contador con
  `UPDATE … WHERE estado = 'borrador'` en su propia transacción; si ya no es un borrador, deshace lo escrito.
- `publicar` exige que el contador no haya cambiado desde que comprobó las condiciones. Si cambió, responde 409
  `publicacion-no-permitida` con la condición nueva `cambios_concurrentes`.
- Adjuntar, `PATCH …/requisitos/{r}`, `confirmar-pendientes` y el cierre de las etapas `extraccion` y `validacion`
  escriben con `escribir_en_borrador`.
- Una licitación publicada nunca reescribe sus requisitos.
- Red de seguridad: clave foránea `ON DELETE RESTRICT` en `vinculos.requisito_id`.

## Out of scope

- Reemplazar, retirar y reextraer documentos (S2-08, S2-08b): usarán `escribir_en_borrador` cuando lleguen.
- El bloqueo pesimista y deshacer tras publicar (alternativas descartadas en el issue).

No toca rutas protegidas ni `ai_sensitive_paths`.
