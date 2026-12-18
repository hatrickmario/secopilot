# Proposal: indexar-repositorio

Issue: [EBI-131](https://linear.app/ebis-lab/issue/EBI-131) · S1-09b · Sprint 1 (mitad «b» de S1-09, decisión P4).
Toca `ai_sensitive_paths` (`ia/**`, el `Embebedor`): necesita HITL-4.

## Why

La valoración (S1-11b) busca evidencias en los fragmentos de los documentos de la empresa (FR-11). El índice debe
filtrar siempre por empresa (FR-27).

## What Changes

- `Embebedor` con bge-m3 y con una implementación determinista para las pruebas (ADR-008 §3.11).
- Troceado parent-child de ADR-003 §2.2 y escritura en Qdrant con `owner_type = empresa`, `owner_id` y `doc_id`.
- Etapa `indexacion` después de `lectura` en el ámbito `repositorio`; si falla, `indexacion_fallida`.
- `buscar_fragmentos(owner_id=…, texto, doc_ids=None)` en `persistencia`, con el filtro de empresa obligatorio.

## Out of scope

- Reranker y fusión de ramas (S1-11b). Tipo, titular y categorías (S4-02). OCR (S2-04).
