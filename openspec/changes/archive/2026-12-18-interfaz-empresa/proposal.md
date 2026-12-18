# Proposal: interfaz-empresa

Issue: [EBI-134](https://linear.app/ebis-lab/issue/EBI-134) · S1-13b · Sprint 1 (mitad «b» de S1-13, decisión P4).
Flujo: [`docs/workflows/tender-management.md`, «Flujo de empresa»](../../../docs/workflows/tender-management.md#flujo-de-empresa).

## Why

Cierra la demo del Sprint 1 por el lado de la empresa (FR-01, FR-33): catálogo, postulación con evidencias y
resultado citado, sobre el proyecto que deja S1-13a.

## What Changes

- Pantallas de catálogo de licitaciones publicadas, postulación (vincular documentos a requisitos, confirmar e
  iniciar el análisis) y resultado por requisito con explicación y página citada.
- El aviso de IA (`AvisoIA`, de S1-13a) en toda carga de la empresa.
- Prueba e2e del flujo de empresa por la API en `backend/tests/e2e/` (`make e2e`, G3).

## Out of scope

- Repositorio de empresa como vista propia (S4-06). Resumen (S6-06).
