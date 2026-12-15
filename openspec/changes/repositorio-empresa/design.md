# Design: repositorio-empresa

## Context

ADR-008 §3.4 (propiedad y aislamiento), §3.5 (rutas del repositorio) y §3.7 (ámbito `repositorio`). Reutiliza
`AlmacenObjetos` de `adjuntar-pdf` y `leer_pdf` de `leer-pdf`. Diseño común en `backlog/sprints/S1-plan.md` §4.

## Public interface

- `POST /api/v1/repositorio/documentos` (empresa), multipart `archivos` → 201 con la misma forma que la subida de una
  licitación (`guardados`, `rechazados`). Duplicado por huella dentro del repositorio de la misma empresa.
- `GET /api/v1/repositorio/documentos` → `{"elementos": [Documento], "total"}` de la empresa de la sesión.
- `GET /api/v1/repositorio/documentos/{documento_id}/contenido` → bytes; 404 si no es de la empresa de la sesión.
- Administración no tiene ruta hacia el repositorio: cualquier `/repositorio/*` con su sesión da 403.
- Fábrica: `certificado_existencia_sint(empresa="SINT-A")` (1 página) y `certificado_experiencia_sint(empresa=
  "SINT-A")` (3 páginas, la 2 sin capa de texto), con contratos cuyo objeto es desarrollo de software.

## Decisions

- Un documento de otra empresa devuelve 404, no 403, para no revelar que existe (ADR-008 §3.4).
- La subida reutiliza las mismas comprobaciones de formato, firma y tamaño de `adjuntar-pdf`.
