# Proposal: operar-documentos

Issue: [EBI-84](https://linear.app/ebis-lab/issue/EBI-84) · S2-08 · Sprint 2. Flujo:
[`docs/workflows/tender-management.md`, «Documentos y requisitos»](../../../docs/workflows/tender-management.md#documentos-y-requisitos):
agregar, reemplazar y eliminar un documento. Diseño común en `backlog/sprints/S2-plan.md` §4.1, §4.2, §4.7 y §4.8.

## Why

PRD §3: en el borrador se pueden agregar, retirar o reemplazar documentos. FR-30: se pueden reintentar las lecturas
fallidas sin invalidar los demás documentos. El planning dividió S2-08 (S2-plan, P9): «Reextraer requisitos» va en
S2-08b (`reextraer-documento`, EBI-156).

## What Changes

- **Agregar** a un borrador ya procesado: el `POST …/documentos` que existe procesa solo el documento nuevo y sus
  propuestas se suman a las que había (lo comprueba esta historia; la subida es la común de EBI-147).
- **Retirar:** `DELETE /api/v1/licitaciones/{l}/documentos/{d}`. El documento queda con vigencia `retirado`, sus
  propuestas dejan de contar sin borrarse y el borrador lo indica.
- **Reemplazar:** `PUT /api/v1/licitaciones/{l}/documentos/{d}` con un archivo. El nuevo ocupa el lugar del anterior,
  con `reemplaza_a`. El anterior queda `retirado` con `reemplazado_por`. Las decisiones de administración se conservan
  donde coinciden el texto literal y la unidad, gracias a `linaje_id` (S2-plan §4.8).
- **Reintentar:** `POST /api/v1/licitaciones/{l}/trabajos/{t}/reintentar` (ADR-008 §3.5) vuelve a poner en cola un
  trabajo fallido de la licitación. Una lectura fallida vuelve a leer solo ese documento.
- **Reconciliación** del documento «En cola» sin trabajo, que deja un doble fallo al encolar y al compensar (revisión
  de #66; S2-plan §4.1). La hace el worker con una función `@acceso_global`.
- Todas las operaciones escriben con `escribir_en_borrador` (EBI-141, S2-plan §4.2): en una licitación publicada no
  se permite ninguna.

## Out of scope

- Reextraer requisitos (S2-08b).
- Conservar los requisitos que administración añadió a mano: añadirlos llega con S3-05, que lo prueba.
- El reanálisis de las postulaciones (S7-02, S7-03).
- Cambiar los documentos de una licitación publicada (fuera del MVP).
- Retirar o reemplazar documentos del repositorio de la empresa (S4-02).
- La interfaz (S2-09).

## HITL

No es HITL-4 y no toca rutas protegidas.

## Limitaciones

- Retirar no se puede deshacer en el MVP: el archivo retirado vuelve a entrar como `duplicado`. Para recuperarlo hay
  que subir otra versión del archivo.
- Los requisitos añadidos a mano (que conserva retirar, según el issue) llegan con S3-05 (EBI-111): lo prueba esa
  historia (P25 del plan).
