# Proposal: adjuntar-pdf

Issue: [EBI-44](https://linear.app/ebis-lab/issue/EBI-44) · S1-04 · Sprint 1. Flujo:
[`docs/workflows/tender-management.md`, «Crear una licitación», paso 3, y «Documentos y requisitos»](../../../docs/workflows/tender-management.md#crear-una-licitación)
(la sección se añade al issue por B6).

## Why

Administración adjunta los pliegos al borrador (FR-02). El original se guarda tal cual en el almacenamiento de
objetos con su huella, y queda en cola para la lectura.

## What Changes

- `POST /api/v1/licitaciones/{licitacion_id}/documentos` (multipart) y `GET` del listado; tabla `documentos`
  (migración) con la huella SHA-256 única por licitación.
- Almacén de objetos (`AlmacenObjetos`: S3 real y en memoria) bajo `administracion/licitaciones/{licitacion_id}/`.
- Comprobación de extensión, firma y tamaño (100 MB por archivo, 500 MB por petición, de `prompts/umbrales.yaml`).
  Formatos admitidos: un parámetro que en este sprint solo contiene PDF.
- Un trabajo `lectura` `pendiente` por documento (la etapa la registra S1-05).
- Fábrica `backend/tests/fabricas/pdf.py` con `SINT-pliego.pdf` mínimo; reportlab 5.1.3 y Pillow 13.0.0 como
  dependencias de desarrollo (ADR-008 §3.13).
- Fila de S1-04 en `eval/comprobaciones-locales.md` y `make comprobar-local`, que ya prepara el PR de planning
  (decisión P2): la historia solo implementa el módulo que lanza.

## Out of scope

- ZIP, DOCX, XLSX y HTML (S2-02, S2-03). Reemplazar y retirar (S2-08). Que una licitación publicada no admita
  documentos (S1-08).
