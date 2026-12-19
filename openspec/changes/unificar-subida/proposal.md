# Proposal: unificar-subida

Issue: [EBI-147](https://linear.app/ebis-lab/issue/EBI-147) · Sprint 2 · historia técnica, lote 1, #1
(`backlog/sprints/S2-plan.md` §4.1 y §5.1). Flujo: [`docs/workflows/tender-management.md`, «Crear la licitación»](../../../docs/workflows/tender-management.md)
y [«Repositorio de documentos de empresa»](../../../docs/workflows/tender-management.md#repositorio-de-documentos-de-empresa).

## Why

`servicios/documentos.py` (licitación) y `servicios/repositorio.py` (empresa) repiten casi el mismo flujo de subida:
nombre, formato, firma, tamaño, huella, duplicado, objeto en S3, fila y trabajo `lectura`. MJ decidió en la revisión
del PR #67 (16-dic) unificarlo al inicio del Sprint 2, antes de S2-02, que añade ZIP y formatos a los dos orígenes.
Con una sola implementación, S2-02, S2-03 y S2-08 cambian un solo sitio.

## What Changes

- `servicios/subida.py` con el flujo común, parametrizado por un `DestinoSubida` (licitación o repositorio de una
  empresa).
- `servicios.documentos.adjuntar` y `servicios.repositorio.cargar` delegan en él y conservan su firma y su
  comportamiento: rechazos, duplicados, compensaciones y versión de la ejecución del repositorio.
- Ningún cambio de contrato ni de la API.

## Out of scope

- La reconciliación del documento «En cola» sin trabajo (revisión del PR #66): va con `reintentar` en S2-08
  (EBI-84, S2-plan §4.1).
- ZIP (S2-02), formatos nuevos (S2-03), reemplazar y retirar (S2-08).
- La escritura en un borrador con `escribir_en_borrador` (EBI-141, siguiente historia del lote).

No toca rutas protegidas ni `ai_sensitive_paths`: no necesita HITL-3 ni HITL-4.
