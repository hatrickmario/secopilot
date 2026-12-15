# Proposal: interfaz-administracion

Issue: [EBI-113](https://linear.app/ebis-lab/issue/EBI-113) · S1-13a · Sprint 1 (mitad «a» de S1-13, decisión P4).
Flujo: [`docs/workflows/tender-management.md`, «Flujo de administración»](../../../docs/workflows/tender-management.md#flujo-de-administración).

## Why

Es la primera pantalla con la que los ingenieros darán feedback (FR-01, FR-33). Recorre el flujo de administración
con lo que ya expone la API, sin añadir lógica.

## What Changes

- Proyecto `frontend/` con React, TypeScript y Vite (ADR-004) y las versiones aprobadas en P5, fijadas en
  `frontend/package-lock.json`.
- Inicio y cierre de sesión; toda ruta sin sesión lleva al inicio de sesión.
- Nueva licitación (código, fichas, elección), detalle del borrador con documentos, avance por etapa, tabla de
  propuestas, filtro de pendientes, confirmar todos, descartar con motivo y publicar.
- Aviso de envío a servicios externos de IA en toda carga.
- Pruebas de la interfaz con Vitest y Testing Library; e2e de navegador con Playwright fuera de la CI.

## Out of scope

- El flujo de empresa (S1-13b). Filtros completos y edición (S3-05, S3-07). Visor de fuente (S3-07).
