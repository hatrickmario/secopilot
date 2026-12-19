# Design: operar-documentos

## Context

ADR-008 §3.5 (rutas de documentos y `POST /licitaciones/{l}/trabajos/{t}/reintentar`), §3.4 (`@acceso_global`) y
§3.7 (cola y huella). Diseño común en `backlog/sprints/S2-plan.md`:

- §4.1: la subida común de EBI-147 y la reconciliación, que se dejó para esta historia.
- §4.2: `escribir_en_borrador` de EBI-141.
- §4.7: vigencia y `documento_vigente` de S2-06.
- §4.8: linaje y huella.

## Public interface

**API**

- `DELETE /api/v1/licitaciones/{licitacion_id}/documentos/{documento_id}` (administración) → 200 `Documento`, con
  `vigencia.efectivo = "retirado"`. Retirar uno ya retirado da 200 sin cambios.
  - Errores: 404 `documento-no-encontrado`; 409 `licitacion-publicada`.
  - El original sigue en S3 y sus bloques y propuestas se conservan.
- `PUT /api/v1/licitaciones/{licitacion_id}/documentos/{documento_id}` (administración), `multipart/form-data` con un
  archivo en `archivo` → 201 `Documento`, el nuevo, en `en_cola` y con `reemplaza_a = documento_id`.
  - Mismas comprobaciones de formato, firma y tamaño que la subida (EBI-147). Si el archivo se rechaza: 422
    `archivo-rechazado` con `causa` (valores de `Causa`).
  - Si su huella ya está en la licitación: 409 `documento-duplicado`, también si es la del propio documento.
  - Reemplazar un documento `retirado`: 409 `documento-retirado`.
  - Otros errores: 404 `documento-no-encontrado`; 409 `licitacion-publicada`.
- `POST /api/v1/licitaciones/{licitacion_id}/trabajos/{trabajo_id}/reintentar` (administración) → 202
  `TrabajoReintentado {"trabajo_id": UUID, "estado": "pendiente"}`.
  - Vale para cualquier etapa de la licitación: `lectura`, `clasificacion`, `extraccion` y `validacion`.
  - Errores: 404 `trabajo-no-encontrado`, si no es de esa licitación; 409 `trabajo-no-fallido`; 409
    `licitacion-publicada`.
- `Documento` añade `reemplaza_a: UUID | null` y `reemplazado_por: UUID | null`.
- `Documento` añade `trabajo_fallido_id: UUID | null`, junto a `causa_fallo`: el id del trabajo `fallido` del documento
  en su versión (el de la etapa más temprana si hubiera varios), que la interfaz (S2-09) pasa a `…/trabajos/{t}/reintentar`.
  `null` si no tiene ninguno.
- `Requisito.huella`: su descripción pasa a «SHA-256 del linaje del documento, la unidad y el texto literal
  normalizado».

- 422 `archivo-rechazado` lleva el campo nuevo `causa` en `Problema` (declarado en `## Contracts changed`).
- Retirar un ZIP (S2-02) retira también sus hijos (`origen_zip_id`), en la misma escritura (S2-plan §4.11).
- El reemplazo hereda las correcciones del usuario sobre `rol`, `version` y `categorias` del documento anterior (no
  la vigencia del usuario).

**Fábricas**

- `backend/tests/fabricas/pdf.py`: `pliego_sint_variante(sufijo: str) -> bytes`. El mismo texto que `pliego_sint_s1()`
  en las mismas páginas, con `sufijo` en los metadatos del PDF, para que la huella del archivo cambie sin cambiar el
  texto. La escribe el dev; el tester solo la importa.

**Dominio y servicios (los usan las pruebas)**

- `secopilot.dominio.requisitos.huella_requisito(linaje_id: UUID, pagina: int, texto_literal: str) -> str`: la misma
  fórmula, con el linaje en lugar del documento.
- `secopilot.servicios.documentos`:
  - `retirar_documento(contenedor, licitacion_id, documento_id, *, owner_id) -> DocumentoConEstado`;
  - `reemplazar_documento(contenedor, licitacion_id, documento_id, archivo: ArchivoSubido, *, owner_id) ->
    DocumentoConEstado`.
- `secopilot.servicios.trabajos.reintentar_trabajo(contenedor, licitacion_id, trabajo_id, *, owner_id) -> Trabajo`.
- `secopilot.trabajos.cola.reconciliar_documentos_sin_trabajo(contenedor) -> int`, marcada `@acceso_global`. Encola la
  `lectura` de cada documento no retirado, de licitación o de repositorio, que no tiene ningún trabajo en su versión
  vigente (en el repositorio, la de su carga: la `version_ambito` de su último trabajo o, si no tiene ninguno, la que
  da `siguiente_version` en ese momento). Además llama a `precedencia.encolar_pendientes` en las licitaciones con
  documentos vigentes y clasificados sin extracción (S2-plan §4.11). Devuelve cuántos encoló. Las pruebas la llaman directamente. El worker la ejecuta al arrancar y después cada 60 s en el
  hilo del latido.

## Decisions

- **Retirar es lógico.** Columna nueva `documentos.retirado_en`. La vigencia `retirado` sale de ella y manda sobre la
  calculada y la del usuario (S2-06). No se borra nada: ni el objeto de S3, ni los bloques, ni las propuestas, ni los
  vínculos de las postulaciones.
- **Linaje (S2-plan §4.8).**
  - Columnas nuevas `documentos.linaje_id`, `reemplaza_a` y `reemplazado_por`.
  - La migración rellena `linaje_id = id`, así que las huellas que ya existen no cambian.
  - Un reemplazo hereda el `linaje_id` del anterior.
  - Las decisiones (`decisiones_requisito`, por licitación y huella) se unen solas a las propuestas nuevas con la misma
    huella. La unidad entra en la huella, así que un texto que cambia de página no conserva su decisión.
- **Reemplazar** crea el documento nuevo con la subida común (§4.1) y, en la misma escritura `escribir_en_borrador`,
  deja el anterior retirado. El nuevo entra en la cadena `lectura` → `clasificacion` → `extraccion` → `validacion`
  como cualquier adjunto. Si falla el S3 del nuevo, se compensa y el anterior no cambia.
- **Reintentar** reutiliza la fila del trabajo, porque la huella del trabajo es única: lo pone en `pendiente` con
  `intentos = 0`, `token_reclamo` y `latido` vacíos, y borra `causa_fallo`. Si vuelve a fallar, la causa queda escrita
  de nuevo. Al terminar bien, la cola sigue la cadena como siempre (`encolar_pendientes` para la extracción, S2-06).
- **Agregar** no sube `version_extraccion`: el documento nuevo encola sus trabajos con la versión vigente, y los
  demás no se repiten porque sus huellas de trabajo ya existen.
- **Reconciliación.** La recuperación es encolar la `lectura`. El intervalo de 60 s es una constante del worker, no
  un umbral de `prompts/umbrales.yaml`, para no hacer HITL-4 esta historia.
- **Requisitos añadidos a mano.** No existen todavía (S3-05): esta historia no los toca. Lo comprobará S3-05.

## Respuestas de la lectura en frío (DoR, 19-dic)

Mandan sobre lo anterior de este archivo.

1. **Códigos.** `documento-no-encontrado` y `trabajo-no-encontrado`, con la convención de `api/errores.py`.
2. **Retirar no se deshace en el MVP.** El documento retirado conserva su fila y su huella. Volver a adjuntar el mismo
   archivo da `duplicado`, y reemplazar otro por él da 409 `documento-duplicado`. Para recuperarlo hay que subir otra
   versión del archivo. Se anota como limitación en el `proposal.md`.
3. **Contrato.** La respuesta 202 es `TrabajoReintentado {trabajo_id, estado}`, y `Problema.causa` (en
   `archivo-rechazado`) se declara en `## Contracts changed`.
4. **Requisitos añadidos a mano.** Pasan a S3-05 (EBI-111), decisión P25 del plan. Se quita el criterio de EBI-84 con
   una nota en los dos issues.
5. **Frase del requisito.** «Texto literal y unidad de extracción», alineada con la huella de S2-plan §4.8.
6. **Herencia en el reemplazo.** El nuevo hereda las correcciones del usuario sobre rol, versión y categorías; la
   vigencia no.
7. **Reconciliación en el repositorio.** Encola con la versión de la carga del documento (la de su último trabajo o, si
   no tiene ninguno, `siguiente_version`) y excluye los retirados. También cubre los documentos de licitación vigentes
   y clasificados sin extracción (S2-06, respuesta 4).
8. **Variantes del pliego.** El dev añade `pliego_sint_variante(sufijo)`, con la firma fijada en «Fábricas».
9. **ADR-008.** §3.7 (reintentar reabre la fila con `token_reclamo` vacío, que se renueva al reclamar) y §3.5 (huella
   con el linaje) se actualizan en el PR: `docs/adr/ADR-008-backend-api.md` entra en el Contact set.

Además: retirar un ZIP retira sus hijos (S2-plan §4.11).
