# Proposal: clasificar-documentos

Issue: [EBI-78](https://linear.app/ebis-lab/issue/EBI-78) · S2-05 · Sprint 2. Flujo:
[`docs/workflows/tender-management.md`, «Documentos y requisitos»](../../../docs/workflows/tender-management.md#documentos-y-requisitos).
Diseño común en `backlog/sprints/S2-plan.md` §4 (§4.2 y §4.7).

## Why

Primera mitad de FR-06. Para aplicar la precedencia entre documentos (PRD §5.5, S2-06) y el reanálisis por categorías
(FR-29, S7-03), cada documento de la licitación necesita su rol, su versión y las categorías de requisito que contiene.
Administración tiene que poder corregirlos, y su corrección manda sobre lo que propone el sistema.

## What Changes

- Etapa `clasificacion` registrada para el ámbito `licitacion`, entre `lectura` y `extraccion` (ADR-008 §3.7). El
  modelo propone rol, versión y categorías a partir del nombre del archivo y del texto de sus primeras unidades.
- Prompt y esquema nuevos en `prompts/clasificacion/v1/`, y módulo `secopilot.ia.clasificacion`.
- Cada documento de una licitación guarda rol, versión, categorías y vigencia, cada uno con el valor del sistema y el
  del usuario. La API los devuelve como `ValorCorregible` (`{sistema, usuario, efectivo}`, S2-plan §4.7).
- `PATCH /api/v1/licitaciones/{licitacion_id}/documentos/{documento_id}` para corregirlos.
- La vigencia se crea con valor del sistema `vigente` y se puede editar. Esta historia no la calcula (S2-06).
- Un fallo del modelo, una salida mal formada o una respuesta sin rol dejan el documento `sin_clasificar`: no recibe
  ningún rol por defecto, no se extraen sus requisitos y la licitación no se puede publicar mientras siga así. Si
  administración le fija el rol a mano, deja de estar `sin_clasificar` y se extraen sus requisitos.
- Fábrica `backend/tests/fabricas/carpeta_proceso.py`: un juego `SINT-` que imita la carpeta de un proceso.
- Grabaciones nuevas en `backend/tests/grabaciones/clasificacion/` con `make grabar`, que puede lanzar un agente
  (S2-plan, P7). La rutina `S2-05-clasificacion` de la comprobación local (la fila la deja el PR de planning).

## Out of scope

- Calcular la vigencia («Sustituido»), los avisos del borrador y el filtro de la extracción (S2-06).
- La interfaz (S2-09).
- Clasificar los documentos del repositorio de la empresa (S4): la etapa no se registra para el ámbito `repositorio`.
- El reanálisis por categorías (S7-02, S7-03).

## HITL

- **HITL-4.** Toca `prompts/**` y `backend/src/secopilot/ia/**`. El PR lleva `## Evaluación local` con la fila
  `S2-05-clasificacion` y `hitl-approved`.
- **Rutas protegidas.** `backend/tests/grabaciones/**`, que graba un agente con `make grabar` (S2-plan, P7) y aprueba
  Fabián. La fila de `eval/comprobaciones-locales.md` ya está en el PR de planning.
