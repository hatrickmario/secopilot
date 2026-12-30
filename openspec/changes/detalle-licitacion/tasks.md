## 1. Tareas

- [x] 1.1 Tipos y funciones del cliente: `ValorCorregible`, `Documento`, `Ficha`, `Aviso` y las seis operaciones
- [x] 1.2 Cabecera con la ficha y «Corregir ficha»
- [x] 1.3 Tabla de documentos con clasificación, vigencia, estado, OCR, calidad y acciones de fila
- [x] 1.4 Secciones «Rechazados» y «Avisos»; solo lectura en una publicada
- [x] 1.5 Etiquetas nuevas en `etiquetas.ts`
- [x] 1.6 Fixture `detalle-borrador.json` y opción `licitacion: "sembrada"` de `crearApiFalsa`
- [x] 1.7 `sembrar_borrador_documentos` y su CLI en `backend/tests/e2e/sembrado.py`
- [x] 1.8 `backend/tests/e2e/test_documentos.py` y `frontend/e2e/detalle-licitacion.spec.ts`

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

Decisiones sobre huecos de `## Public interface` (L3):

- Una fila retirada no tiene acciones. Un ZIP no tiene «Corregir» ni «Reextraer requisitos»; sí «Reemplazar» y
  «Retirar», y «Reintentar» si tiene un trabajo fallido.
- Tras cada operación, también si falla, se vuelven a pedir los documentos, la licitación (avisos), el avance y las
  propuestas. Una respuesta anterior que llega tarde no pisa una más reciente. Durante el sondeo se releen además los
  documentos, porque el avance del OCR solo lo traen ellos.
- El error de una operación sale con `role="alert"` en el formulario o junto a la fila, y el formulario sigue abierto
  con lo escrito. El foco va al primer control al abrir, al botón de origen al cancelar o corregir, y a la fila tras
  reemplazar, retirar, reintentar o reextraer. En el `alertdialog` empieza en «Cancelar» y Escape lo cierra.
- El `PATCH` de ficha y de documento envía solo lo cambiado; sin cambios no se envía nada. «Usar el valor del sistema»
  envía `null` al guardar. En la ficha, vaciar un campo corregido envía `null`.
- El presupuesto viaja como cadena decimal exacta. La interfaz rechaza separadores de miles («200.000» se leería como
  200). La fecha se escribe en hora de Bogotá y viaja en ISO 8601 con `-05:00`.
- Hay etiquetas en español para roles, versiones, vigencias, causas de rechazo y de fallo conocidas,
  `documentos_sin_clasificar` y `documento-no-reextraible`; un valor desconocido se muestra tal cual.
- Las páginas sin texto (`paginas_requieren_ocr`) solo se listan, como «Páginas sin leer», si no hay avance de OCR
  (`paginas_ocr` nulo: no hay motor o no ha empezado).
- En un documento `sin_clasificar` sin rol del usuario, «Guardar» envía el rol elegido aunque coincida con el del
  sistema: es la forma de confirmarlo.
- Una fecha de cierre a medio escribir da error y no envía nada.
- El presupuesto se muestra con los separadores de es-CO y sus decimales exactos; se sigue enviando sin separadores.
- La carga de una licitación admite PDF, DOCX, XLSX, HTML y ZIP (el campo conserva el nombre «Documentos PDF», que
  usan las pruebas). La carga de evidencias sigue admitiendo solo PDF.
- «Rechazados» y «Avisos» no se pintan si están vacíos; en una publicada no se pinta la columna «Acciones».
- Los requisitos con `en_ultima_extraccion: false` o `documento_vigente: false` se muestran como hasta ahora: el
  design no pide pantalla nueva.
