# Proposal: detalle-licitacion

Issue: [EBI-101](https://linear.app/ebis-lab/issue/EBI-101) · S2-09 · Sprint 2 (lote 2, #3). Flujo:
[`docs/workflows/tender-management.md`, «Crear la licitación» y «Documentos y requisitos»](../../../docs/workflows/tender-management.md#documentos-y-requisitos).

## Why

Administración tiene que comprobar, durante la carga, qué se guardó, qué se omitió y de qué ZIP viene cada documento
(ADR-004). También tiene que ver la clasificación, la vigencia, la calidad de lectura y los avisos del borrador, y
corregir lo que el sistema propuso (FR-02, FR-06, FR-28, FR-30). El lote 1 deja todo eso en la API; esta historia lo
muestra y lo edita.

## What Changes

- **Documentos.** La tabla de documentos del detalle muestra, por documento:
  - el nombre (con la ruta dentro del ZIP);
  - el rol, la versión, las categorías y la vigencia, con «(corregido)» cuando el valor es del usuario;
  - el estado de procesamiento, el avance del OCR y la calidad de lectura, con la marca «Lectura deficiente»;
  - la causa, si falló.
- **Rechazados.** Una sección «Rechazados» con los archivos que no se guardaron dentro de un ZIP, con su causa.
- **Avisos.** Una sección «Avisos» con los avisos del borrador, con el texto que entrega la API.
- **Ficha.** La cabecera muestra la ficha con sus siete datos. Fecha de cierre y presupuesto se pueden corregir en el
  borrador y muestran si el valor es de SECOP II o del usuario.
- **Operaciones en el borrador.**
  - Corregir rol, versión, categorías y vigencia de un documento.
  - Agregar, reemplazar y retirar un documento.
  - Reintentar un documento en «Lectura fallida» o `sin_clasificar` (fijando antes el rol a mano).
  - Reextraer sus requisitos.
  - En una licitación publicada todo queda en solo lectura.
- **e2e.**
  - El escenario «documentos» de `make e2e` (`backend/tests/e2e/test_documentos.py`) comprueba por la API los datos y
    las operaciones sobre un borrador sembrado.
  - El e2e de navegador (`frontend/e2e/detalle-licitacion.spec.ts`) comprueba lo que solo se ve en pantalla.

## Out of scope

- Tabla de requisitos con filtros avanzados y visor de fuente (S3-07). Lanzar el reanálisis (S7-02, S7-03).
- Cambiar la API: esta historia solo consume lo que dejan los changes del lote 1 (ver `design.md`, «Dependencias»).
