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

## Respuestas de la lectura en frío (DoR, 15-dic)

1. **Cómo se ejecuta una fila de `eval/comprobaciones-locales.md`.**
   - `comprobaciones_locales` tiene un diccionario `RUTINAS = {"S1-04-sha": …}`, del `Id` de la fila a una función.
   - Una fila sin rutina sale como «sin rutina, se salta». Cada historia añade la suya.
   - Las claves salen de `SECOPILOT_CLAVE_ADMIN` y `SECOPILOT_CLAVE_SINT_A`.
   - El código del proceso es el primer segmento de la ruta del archivo (`CO1.NTC.10633812`). El borrador se crea con
     el cliente de SECOP II que tenga la API levantada.
2. **Gold set.** El módulo recibe la carpeta raíz por argumento: `--raiz <ruta>`, y `make comprobar-local
   RAIZ=<ruta>`.
   - La da el ingeniero, que es quien lo ejecuta. El código no lee ninguna variable de entorno del gold set.
   - Las pruebas usan `tmp_path` con un PDF `SINT-`.
   - El agente escribe el código, pero no lo ejecuta contra la carpeta real ni nombra la variable. Así se cumple la
     regla de CLAUDE.md, que prohíbe que un agente llegue a esos archivos.
   - El revisor del PR de planning confirma esta lectura.
3. **Trabajo que se encola.**
   - `encolar(ambito="licitacion", ambito_id=licitacion_id, etapa="lectura", unidad_id=documento_id,
     version_ambito=licitacion.version_extraccion)`. La migración añade `version_extraccion INT NOT NULL DEFAULT 1`
     a `licitaciones`.
   - La ejecución de S1-12b se abre al encolar.
   - Mientras `lectura` no esté registrada, el trabajo se queda `pendiente` (`cola-trabajos`, respuesta 4).
4. **Límites.**
   - Más de `subida_max_peticion_mb` en la petición da 413 `peticion-demasiado-grande` a la petición entera. Se
     comprueba por `Content-Length` y mientras se lee.
   - Por archivo: causa `tamano_excedido`.
   - `formatos_admitidos` vive en `umbrales.yaml`.
5. **Objeto y nombre.**
   - Clave del objeto: `administracion/licitaciones/{licitacion_id}/documentos/{documento_id}`.
   - La extensión no distingue mayúsculas.
   - `nombre` es el nombre base del archivo (sin carpetas), cortado a 255 caracteres.
6. **Ya hecho por el planning.**
   - reportlab y Pillow ya están en el grupo `dev`: la tarea 1.1 queda en comprobarlo.
   - La fila S1-04 y `make comprobar-local` ya existen.
   - En Linear, S1-04 queda bloqueada también por S1-12b.
7. **Fábricas.** Las escribe el dev, no el tester: un commit `Role: tester` solo toca `backend/tests/aceptacion/`.
   Las pruebas del tester importan `tests.fabricas.pdf.pliego_sint` con la firma de arriba y están en rojo hasta
   que exista.
