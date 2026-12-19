# Proposal: leer-docx-xlsx-html

Issue: [EBI-47](https://linear.app/ebis-lab/issue/EBI-47) · S2-03 · Sprint 2. Flujo:
[`docs/workflows/tender-management.md`, «Crear la licitación»](../../../docs/workflows/tender-management.md) y
[«Repositorio de documentos de empresa»](../../../docs/workflows/tender-management.md#repositorio-de-documentos-de-empresa).

## Why

FR-02 admite PDF, DOCX, XLSX y la página HTML del proceso, y FR-05 fija el localizador de cada formato: párrafo, fila
de tabla o nota en DOCX; hoja y rango en XLSX; numeral del cuestionario o encabezado en HTML. Hasta ahora solo se leía
PDF. El objetivo del sprint es que cualquier proceso entre completo, y la mitad de los requisitos de un proceso pueden
estar en el cuestionario de SECOP II (PRD §12).

## What Changes

- Lectores nuevos en `lectores/` con las bibliotecas de ADR-005: python-docx 1.2.0 (con las notas al pie leídas del
  XML), openpyxl 3.1.5 y html5lib 1.1. Producen bloques con el mismo modelo que el PDF.
- **Unidad lógica y localizador** (P16, §4.3 del plan): `pagina` pasa a ser la unidad de extracción y `Bloque` y
  `Requisito` añaden `localizador`; `caja` pasa a ser opcional (solo PDF).
- La subida admite `docx`, `xlsx` y `html` (`formatos_admitidos` de `prompts/umbrales.yaml`), con su firma.
- La extracción trabaja por unidad en los tres formatos (con `ClienteSimulado` en las pruebas; sin grabación nueva) y
  cada requisito lleva el localizador de su bloque.
- La calidad de lectura de estos formatos es 1 (S2-04c).
- Los dos orígenes: DOCX y XLSX también en el repositorio de la empresa, indexados con su `owner_id`. La página HTML del
  proceso solo en la licitación.
- Fila `S2-03-formatos` de comprobaciones locales y su rutina.

## Out of scope

- Imágenes incrustadas, gráficos, encabezados y pies de página de DOCX.
- Abrir la cita en el visor (S3-07).
- Clasificar el documento (S2-05): el rol «cuestionario» lo da la clasificación.

## HITL y rutas protegidas

**HITL-4:** toca `lectores/**`, `prompts/umbrales.yaml` y añade dependencias a `uv.lock` (no son
`ai_sensitive_packages`). El PR lleva `## Evaluación local` con la fila `S2-03-formatos` y `S1-06-extraccion` sin
regresión. La fila de `eval/comprobaciones-locales.md` la deja el PR de planning.
