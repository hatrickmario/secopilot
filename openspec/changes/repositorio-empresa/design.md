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
- Fábricas (`backend/tests/fabricas/pdf.py`): `certificado_existencia_sint_a()` (1 página) y
  `certificado_experiencia_sint_a()` (3 páginas, la 2 sin capa de texto), sin parámetro de empresa, con contratos cuyo
  objeto es desarrollo de software (respuesta 6).

## Decisions

- Un documento de otra empresa devuelve 404, no 403, para no revelar que existe (ADR-008 §3.4).
- La subida reutiliza las mismas comprobaciones de formato, firma y tamaño de `adjuntar-pdf`.

## Respuestas de la lectura en frío (DoR, 15-dic)

1. **Tablas.**
   - La misma tabla `documentos`: `licitacion_id` pasa a ser nulo, y se añaden `tipo_propietario` (`licitacion` |
     `empresa`) y `owner_id`.
   - El índice único pasa a ser (`tipo_propietario`, `coalesce(licitacion_id, owner_id)`, `huella_sha256`). Como
     MariaDB no indexa expresiones, se usa una columna generada `ambito_id`.
   - Los bloques van en la misma tabla `bloques`.
   - Se añade la tarea 1.0: la migración.
2. **Cómo se comprueba la lectura.** `Documento` (la misma forma que en `leer-pdf`) da `estado`, `paginas` y
   `paginas_requieren_ocr`, y la prueba los usa. No hay ruta de bloques del repositorio en S1.
3. **FR.** Las pruebas de carga llevan `fr("FR-02")`, las de guardado `fr("FR-03")` y las de aislamiento
   `fr("FR-27")`. La etiqueta FR-11 sale de EBI-94: es de S1-09b.
4. **Issue.** La verificación queda en `make integracion` con MariaDB y S3. Qdrant y el embebedor son de S1-09b. El
   issue se limpia.
5. **Errores.**
   - El documento de otra empresa da 404 `documento-no-encontrado`.
   - Todas las rutas `/repositorio/**` son `x-perfil: empresa`: administración recibe 403 `perfil-no-autorizado`,
     también al descargar.
6. **Fábricas (las escribe el dev).**
   - `certificado_existencia_sint_a()` (1 página) con la constante `OBJETO_SOCIAL_SINT_A` = «Desarrollo,
     mantenimiento y soporte de software y consultoría en tecnologías de la información».
   - `certificado_experiencia_sint_a()` (3 páginas; la 2 es solo imagen) con el contrato `SINT-C-001`, de objeto
     «Desarrollo y mantenimiento de un sistema de información para la gestión documental».
   - S1-09b busca `OBJETO_SOCIAL_SINT_A`.
