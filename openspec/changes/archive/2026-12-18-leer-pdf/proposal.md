# Proposal: leer-pdf

Issue: [EBI-66](https://linear.app/ebis-lab/issue/EBI-66) · S1-05 · Sprint 1. Toca `ai_sensitive_paths`
(`lectores/**`) y `ai_sensitive_packages` (`pdfplumber`): necesita HITL-4.

## Why

La extracción, la validación y las citas trabajan sobre bloques de texto con su localizador (FR-05). ADR-005 fija
pdfplumber; el spike S0-06 mostró que la tabla de indicadores intercalaba celdas y rompía 5 de 95 citas.

## What Changes

- Lector de PDF con pdfplumber 0.11.11 (la versión del spike S0-06): bloques por página con página y caja; cada fila
  de una tabla en un bloque propio.
- Página sin texto marcada «requiere OCR», sin bloques. PDF ilegible: documento `error_lectura` con causa.
- Etapa `lectura` registrada en la cola: un trabajo por documento. Tabla `bloques` (migración).
- `GET /api/v1/licitaciones/{licitacion_id}/documentos/{documento_id}/bloques`.
- Fila de S1-05 en `eval/comprobaciones-locales.md` (la escribe el PR de planning).

## Out of scope

- OCR y calidad de 0 a 1 (S2-04). Otros formatos (S2-03). La clasificación (S2-05).
