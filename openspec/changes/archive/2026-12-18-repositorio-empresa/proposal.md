# Proposal: repositorio-empresa

Issue: [EBI-94](https://linear.app/ebis-lab/issue/EBI-94) · S1-09a · Sprint 1 (mitad «a» de S1-09, decisión P4).
Flujo: [`docs/workflows/tender-management.md`, «Repositorio de documentos de empresa»](../../../docs/workflows/tender-management.md#repositorio-de-documentos-de-empresa)
(añadida al issue por B6).

## Why

Cada empresa tiene un repositorio propio y reutilizable (FR-03). Sus documentos se leen igual que los de una
licitación y nadie más los ve (FR-27).

## What Changes

- `POST /api/v1/repositorio/documentos` (multipart) y `GET`, más `GET …/{documento_id}/contenido`, para la empresa de
  la sesión. Documentos con `tipo_propietario = empresa` y `owner_id` = `empresa_id`, en S3 bajo `empresas/{owner_id}/`.
- Ámbito `repositorio` en la cola con la etapa `lectura` (la misma de S1-05).
- Certificados sintéticos de `SINT-A` en la fábrica.
- Fila de S1-09a en `eval/comprobaciones-locales.md` (la escribe el PR de planning).

## Out of scope

- La indexación y la búsqueda (S1-09b). Tipo, titular y categorías (S4-02). Datos estructurados (S4-03). OCR (S2-04).
