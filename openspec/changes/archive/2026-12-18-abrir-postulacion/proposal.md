# Proposal: abrir-postulacion

Issue: [EBI-96](https://linear.app/ebis-lab/issue/EBI-96) · S1-10 · Sprint 1. Flujo:
[`docs/workflows/tender-management.md`, «Postulación de empresa», pasos 1 y 2](../../../docs/workflows/tender-management.md#postulación-de-empresa).

## Why

La empresa consulta el catálogo, abre o retoma su postulación y asocia evidencias a cada requisito (FR-01, FR-31).
Dos empresas sobre la misma licitación no se ven entre sí (FR-27).

## What Changes

- Catálogo de licitaciones publicadas con sus requisitos activos y sus fuentes (sobre `CatalogoPublicado`).
- `POST /api/v1/postulaciones` (abre o recupera), `GET /api/v1/postulaciones` y `GET …/{postulacion_id}`; tabla
  `postulaciones` (migración) con índice único (`owner_id`, `licitacion_id`).
- `PUT …/requisitos/{requisito_id}/evidencias` (documentos del repositorio) y `POST` (sube al repositorio y vincula);
  tabla `vinculos` (migración).

## Out of scope

- Quitar o cambiar un vínculo (S5-04). Sugerir evidencias. Retirar una postulación.
