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
- `GET /api/v1/postulaciones` → las de la empresa de la sesión, como `{"elementos": [Postulacion], "total": int}`
  (convención de ADR-008 §3.5, sin `limite` ni `desplazamiento` por ahora). `GET /api/v1/postulaciones/{postulacion_id}` → 404 si
  es de otra empresa.
- `PUT /api/v1/postulaciones/{postulacion_id}/requisitos/{requisito_id}/evidencias` con
  `{"documento_ids": [uuid]}` → 200 `{"documento_ids": [uuid]}` con la lista guardada; un documento que no es de la empresa: 404
  `documento-no-encontrado` y no se guarda nada.
- `POST …/evidencias` (multipart `archivos`) → 201: guarda en el repositorio (como `repositorio-empresa`) y vincula.

## Decisions

- Un vínculo une `requisito_id` y `documento_id` dentro de una postulación, con `owner_id` de la empresa.
- `PUT` reemplaza la lista del requisito; quitar un vínculo existente desde la API queda para S5-04, así que en este
  sprint `PUT` solo admite añadir (si falta alguno de los ya vinculados: 409 `quitar-no-disponible`).

## Respuestas de la lectura en frío (DoR, 15-dic)

1. **Qué se puede vincular.**
   - Solo un documento `procesado` de la empresa, con `indexacion` hecha. Si no lo está: 409
     `documento-no-vinculable`, con su `estado`.
   - `POST …/evidencias` guarda el archivo en el repositorio y encola `lectura` → `indexacion`, como `POST
     /repositorio/documentos`.
   - Vincula el documento al momento, aunque todavía no esté procesado. Confirmar lo exige procesado
     (`confirmar-analisis`, respuesta 7).
2. **Respuesta de `POST …/evidencias`.**
   - Es 201 `{guardados: [Documento & {existente: bool}], rechazados: [{nombre, causa}]}`.
   - Si llega un duplicado por huella de un documento del repositorio, se vincula el existente, con
     `existente: true`.
3. **Errores.**
   - 404 `postulacion-no-encontrada`: la postulación no existe o es de otra empresa.
   - 404 `licitacion-no-encontrada`: la licitación está en borrador o no existe.
   - 404 `requisito-no-encontrado`: el requisito no es de esa licitación.
   - Administración recibe 403 `perfil-no-autorizado` en todas las rutas `/postulaciones/**`.
4. **Catálogo.** Lo implementa S1-08 (`publicar-licitacion`, respuesta 5); aquí solo se prueba. Se quita de «What
   Changes».
5. **Datos.**
   - El tester de S1-08 crea el helper `licitacion_con_requisitos` y este usa `licitacion_publicada_s1(…)` encima de
     él.
   - La evidencia nueva es `certificado_experiencia_sint_a()`.
6. **Linear.** EBI-96 queda bloqueada también por EBI-131.
