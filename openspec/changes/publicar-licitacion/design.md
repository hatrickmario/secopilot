# Design: publicar-licitacion

## Context

ADR-008 §3.5 (rutas), §3.7 (estados de revisión y de licitación) y §3.4 (`CatalogoPublicado`). Diseño común en
`backlog/sprints/S1-plan.md` §4.

## Public interface

- `PATCH /api/v1/licitaciones/{licitacion_id}/requisitos/{requisito_id}` (administración) con
  `{"accion": "confirmar"}` o `{"accion": "descartar", "motivo": str}` → 200 `Requisito`. Descartar sin motivo o con
  motivo vacío: 422. Confirmar o descartar algo que no está `pendiente_revision`: 409 `transicion-no-valida`.
- `POST /api/v1/licitaciones/{licitacion_id}/requisitos/confirmar-pendientes` → 200
  `{"confirmados": int}`; solo cambia los `pendiente_revision`.
- `Requisito` añade `decidido_por: str | null`, `decidido_en`, `motivo_descarte: str | null`.
- `POST /api/v1/licitaciones/{licitacion_id}/publicar` → 200 `Licitacion` en estado `publicada`, o 409
  `publicacion-no-permitida` con `condiciones_incumplidas: ["sin_documentos_vigentes" | "documentos_en_proceso" |
  "requisitos_pendientes"]`.
- Con la licitación `publicada`: adjuntar, `PATCH` de requisitos y `confirmar-pendientes` dan 409
  `licitacion-publicada`.
- Para una empresa, `GET /api/v1/licitaciones` y `GET …/requisitos` de una publicada devuelven los requisitos
  activos: `confirmado` y `validado_automaticamente`.

## Decisions

- Las decisiones se guardan por (`licitacion_id`, `huella`) para que sobrevivan a una reextracción (ADR-008 §3.5).
- «Documento en proceso» es `en_cola` o `en_procesamiento` (estado derivado de la cola). Un documento con
  `error_lectura` o `extraccion_fallida` no bloquea la publicación: cuenta como vigente sin requisitos.
