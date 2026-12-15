# Design: abrir-postulacion

## Context

ADR-008 §3.4 (postulación, aislamiento, `CatalogoPublicado`) y §3.5 (rutas de empresa). Diseño común en
`backlog/sprints/S1-plan.md` §4.

## Public interface

- Catálogo: `GET /api/v1/licitaciones` y `GET /api/v1/licitaciones/{licitacion_id}/requisitos` con sesión de empresa
  (de `borrador-desde-secop` y `publicar-licitacion`). Cada requisito trae su fuente: `documento_id`, `pagina` y
  `texto_literal`.
- `POST /api/v1/postulaciones` (empresa) con `{"licitacion_id"}` → 201 `Postulacion` si es nueva, 200 si ya existía.
  Licitación en borrador o inexistente: 404.
- `Postulacion`: `{"id", "licitacion_id", "estado": "borrador" | "enviada", "requisitos": [{"requisito_id",
  "texto_literal", "tipo", "categoria", "evidencias": [documento_id]}], "sin_evidencia": int}`.
- `GET /api/v1/postulaciones` → las de la empresa de la sesión. `GET /api/v1/postulaciones/{postulacion_id}` → 404 si
  es de otra empresa.
- `PUT /api/v1/postulaciones/{postulacion_id}/requisitos/{requisito_id}/evidencias` con
  `{"documento_ids": [uuid]}` → 200 con la lista guardada; un documento que no es de la empresa: 404
  `documento-no-encontrado` y no se guarda nada.
- `POST …/evidencias` (multipart `archivos`) → 201: guarda en el repositorio (como `repositorio-empresa`) y vincula.

## Decisions

- Un vínculo une `requisito_id` y `documento_id` dentro de una postulación, con `owner_id` de la empresa.
- `PUT` reemplaza la lista del requisito; quitar un vínculo existente desde la API queda para S5-04, así que en este
  sprint `PUT` solo admite añadir (si falta alguno de los ya vinculados: 409 `quitar-no-disponible`).
