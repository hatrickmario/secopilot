# Proposal: calidad-lectura

Issue: [EBI-155](https://linear.app/ebis-lab/issue/EBI-155) · S2-04c · Sprint 2 (división de S2-04, EBI-48; P9 de
`backlog/sprints/S2-plan.md`). Flujo: [`docs/workflows/tender-management.md`, «Validar requisitos antes de
publicar»](../../../docs/workflows/tender-management.md).

## Why

FR-05 pide una calidad de 0 a 1 por página y la marca «Lectura deficiente» bajo el umbral, y que las propuestas que
salen de esa página la hereden. Ningún issue fijaba cómo se calcula, también para el texto nativo (review A24). El
planning (P3) decidió una heurística determinista, la misma para texto nativo y OCR, con umbral inicial 0,80 [Sup].

## What Changes

- `dominio/calidad.py`: `calidad_unidad`, pura y determinista (§4.4 del plan; la lista exacta en `design.md`).
- La etapa `lectura` calcula la calidad de cada página con texto, en los dos orígenes (licitación y repositorio de la
  empresa), y la guarda con la lectura.
- `prompts/umbrales.yaml` añade `calidad_lectura_umbral: 0.80`.
- La API devuelve, por documento, la calidad de cada página, la del documento (la de su peor página) y las páginas
  con «Lectura deficiente».
- Las propuestas que salen de una página con la marca llevan `lectura_deficiente: true` y quedan `pendiente_revision`
  con el motivo `lectura_deficiente`, sin pasar por el agente validador.
- Fila `S2-04c-calidad` de comprobaciones locales y su rutina.

## Out of scope

- El OCR (S2-04, EBI-48), que reutiliza esta calidad para las páginas escaneadas.
- Reconocer la estructura de las tablas (EBI-135); aquí solo se acepta la señal `tabla_sin_estructura`.
- Mostrar la calidad en la interfaz (S2-09).

## HITL y rutas protegidas

**HITL-4:** toca `prompts/umbrales.yaml` y el cargador de umbrales de `ia/` (la calidad se calcula en `dominio/` y
`servicios/lectura.py`; `lectores/` no cambia). El PR lleva
`## Evaluación local` con la fila `S2-04c-calidad` (calidad por página del pliego de la demo) y `S1-06-extraccion` sin
regresión. La fila de `eval/comprobaciones-locales.md` la deja el PR de planning.
