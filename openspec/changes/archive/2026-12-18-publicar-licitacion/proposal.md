# Proposal: publicar-licitacion

Issue: [EBI-75](https://linear.app/ebis-lab/issue/EBI-75) · S1-08 · Sprint 1. Flujo:
[`docs/workflows/tender-management.md`, «Validar requisitos antes de publicar», paso 3, y «Publicar la licitación»](../../../docs/workflows/tender-management.md#publicar-la-licitación).

## Why

Administración resuelve lo que el agente dejó pendiente y publica (FR-09, FR-20, FR-01). Publicar deja la licitación
en solo lectura y la abre a las empresas.

## What Changes

- `PATCH /api/v1/licitaciones/{licitacion_id}/requisitos/{requisito_id}` (confirmar, o descartar con motivo) y
  `POST …/requisitos/confirmar-pendientes`, con el usuario que decide.
- `POST /api/v1/licitaciones/{licitacion_id}/publicar` con las tres condiciones del flujo; 409 con la que falta.
- Solo lectura de una licitación publicada: no admite adjuntar, confirmar ni descartar.
- Catálogo: la licitación publicada aparece para las empresas con sus requisitos activos.

## Out of scope

- Editar, añadir, restaurar y revisar requisitos validados (S3-05). Reabrir una licitación publicada (fuera del MVP).
