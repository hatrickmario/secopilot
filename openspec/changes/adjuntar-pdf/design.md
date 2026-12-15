# Design: adjuntar-pdf

## Context

ADR-008 §3.4 (ruta en S3), §3.5 (subidas), §3.12 (límites) y §3.13 (fábricas). ADR-001 (almacenamiento). Diseño
común en `backlog/sprints/S1-plan.md` §4.

## Public interface

- `POST /api/v1/licitaciones/{licitacion_id}/documentos` (administración), multipart con uno o más campos `archivos`
  → 201 `{"guardados": [Documento], "rechazados": [{"nombre", "causa"}]}`. Causas: `duplicado`,
  `formato_no_admitido`, `firma_no_coincide`, `tamano_excedido`. Un rechazo no afecta a los demás archivos ni a los
  ya adjuntados. Si todos se rechazan, la respuesta sigue siendo 201 con `guardados` vacío.
- `Documento`: `{"id", "nombre", "huella_sha256", "tamano_bytes", "estado"}`, con `estado` de ADR-008 §3.7
  (`en_cola` al adjuntar).
- `GET /api/v1/licitaciones/{licitacion_id}/documentos` → `{"elementos": [Documento], "total"}`.
- `GET /api/v1/licitaciones/{licitacion_id}/documentos/{documento_id}/contenido` → los bytes originales.
- `backend/tests/fabricas/pdf.py`: `pliego_sint(paginas: int = 1, texto: str | None = None) -> bytes`.
- `python -m secopilot.harness.comprobaciones_locales` (lo lanza `make comprobar-local`): lee las filas de
  `eval/comprobaciones-locales.md`, ejecuta cada una contra la API levantada en local con la cuenta de
  administración de `make cuentas` y escribe el resultado en `eval/corridas/comprobaciones-<fecha>.md`. Vive en
  `backend/src/secopilot/harness/comprobaciones_locales.py` porque solo habla con la API por HTTP.

## Decisions

- La firma de PDF es `%PDF-` en los primeros 1.024 bytes.
- La prueba del límite de tamaño usa un límite reducido inyectado en el `Contenedor`, no un archivo de 100 MB.
- El rechazo de RAR se prueba por extensión y por firma; la prueba no afirma nada sobre DOCX (lo añade S2-03).
- `make comprobar-local` nunca corre en la CI ni lo lanzan los agentes: lo ejecuta un ingeniero y pega la salida en
  el close.
