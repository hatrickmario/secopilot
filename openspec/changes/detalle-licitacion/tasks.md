## 1. Tareas

- [ ] 1.1 Tipos y funciones del cliente: `ValorCorregible`, `Documento`, `Ficha`, `Aviso` y las seis operaciones
- [ ] 1.2 Cabecera con la ficha y «Corregir ficha»
- [ ] 1.3 Tabla de documentos con clasificación, vigencia, estado, OCR, calidad y acciones de fila
- [ ] 1.4 Secciones «Rechazados» y «Avisos»; solo lectura en una publicada
- [ ] 1.5 Etiquetas nuevas en `etiquetas.ts`
- [ ] 1.6 Fixture `detalle-borrador.json` y opción `licitacion: "sembrada"` de `crearApiFalsa`
- [ ] 1.7 `sembrar_borrador_documentos` y su CLI en `backend/tests/e2e/sembrado.py`
- [ ] 1.8 `backend/tests/e2e/test_documentos.py` y `frontend/e2e/detalle-licitacion.spec.ts`

## 2. Lista de pruebas

Aceptación con Vitest y Testing Library en `frontend/src/aceptacion/detalle.test.tsx`, con la API simulada y el id
del escenario al principio del nombre (`[detalle-licitacion:<slug>]`). Las escribe el agente tester (L4).

- `detalle-licitacion:documentos-del-borrador-sembrado`
- `detalle-licitacion:rechazados-del-zip`
- `detalle-licitacion:lectura-fallida-con-reintento`
- `detalle-licitacion:documento-sin-clasificar`
- `detalle-licitacion:corregir-la-version-de-un-documento`
- `detalle-licitacion:corregir-el-presupuesto`
- `detalle-licitacion:avisos-del-borrador-sembrado`
- `detalle-licitacion:reemplazar-y-retirar`
- `detalle-licitacion:reextraer-un-documento`
- `detalle-licitacion:solo-lectura-en-una-publicada`

En Vitest, «tras recargar» es volver a montar la pantalla contra la misma API simulada, que guarda lo corregido.

Verificación del dev en G3 (CI y `make e2e`), sin marcador `scenario` (`trace` solo lee G1 y Vitest, S2-plan §4.11):
`backend/tests/e2e/test_documentos.py`, escenario «documentos». Siembra el borrador y recorre sus documentos, su
ficha y sus avisos: cada dato que la vista muestra está en la respuesta de la API. Las correcciones (ficha y `PATCH`
de documento) persisten como valor del usuario, y retirar deja el documento `retirado`. Agregar, reemplazar,
reintentar y reextraer responden 201 o 202 y dejan el documento en `en_cola`, `en_procesamiento` o `procesado`, con
el worker determinista de `tests/e2e/worker_determinista.py`. En una licitación publicada, cada operación responde
409 `licitacion-publicada`.

e2e de navegador (ingeniero, `make e2e-navegador`): `frontend/e2e/detalle-licitacion.spec.ts`. Comprueba que el
detalle del borrador sembrado muestra la ruta del ZIP, la marca «Lectura deficiente», los rechazados y los avisos;
corrige la versión y el presupuesto, recarga y siguen ahí.

## Contact set

- `frontend/src/api/cliente.ts`
- `frontend/src/pantallas/**`
- `frontend/src/etiquetas.ts`
- `frontend/src/etiquetas.test.ts`
- `frontend/src/aceptacion/**`
- `frontend/src/estilos.css`
- `frontend/e2e/**`
- `backend/tests/e2e/sembrado.py`
- `backend/tests/e2e/test_documentos.py`
- `backend/tests/e2e/conftest.py`

## Contracts changed

none

## Desviaciones

Ninguna todavía. El PR de la historia anota aquí lo que se aparte de `## Public interface` (L3).
