# Design: detalle-licitacion

## Context

- ADR-004 (React, Vite y lo que comprueba administración durante la carga) y ADR-008 §3.5 (rutas) y §3.7 (estados y
  etiquetas).
- Diseño común en `backlog/sprints/S2-plan.md`: §4.3 (localizador), §4.4 (calidad), §4.5 (OCR), §4.7 (documento
  clasificado, `ValorCorregible` y vigencia), §4.8 (linaje) y §4.9 (sembrado).
- Va la última del lote 2: empieza cuando S2-08b (`reextraer-documento`, lote 1, #18) está fusionada. Así consume la
  API ya fusionada.
- Parte del borrador sembrado de `backend/tests/e2e/sembrado.py`, que crea EBI-154 (`tabla-requisitos-completa`) y
  esta historia amplía. La prueba no ejecuta OCR ni llama al modelo.

## Dependencias

Los nombres exactos de la API los fija el change de cada historia del lote 1. Esta interfaz usa los de
`S2-plan.md` §4. Si el change fusionado los cambia, el PR de esta historia lo anota en `## Desviaciones` y sigue el
del change.

| Dato u operación | Change que lo fija |
|---|---|
| `tipo_contenido`, `origen_zip_id`, `ruta_interna` y `rechazados: [{ruta_interna, causa, existente_id}]` | `descomprimir-zip` (S2-02) |
| `calidad` del documento y `paginas_lectura_deficiente` | `calidad-lectura` (S2-04c) |
| `paginas_ocr: {hechas, total}` | `ocr-segundo-plano` (S2-04) |
| `rol`, `version`, `categorias` y `vigencia` como `ValorCorregible`; `sin_clasificar`; `PATCH …/documentos/{d}` | `clasificar-documentos` (S2-05) |
| Vigencia calculada (`sustituido`) y `avisos` de la licitación | `precedencia-documentos` (S2-06) |
| `fecha_cierre` y `presupuesto_oficial` como `ValorCorregible`; `PATCH /licitaciones/{l}` | `corregir-ficha` (S2-07) |
| `PUT` y `DELETE …/documentos/{d}`, `retirado` y `reemplazado_por`; `POST …/trabajos/{t}/reintentar` y el id del trabajo fallido de un documento (`Documento.trabajo_fallido_id`) | `operar-documentos` (S2-08) |
| `POST …/documentos/{d}/reextraer` y `Documento.revision` | `reextraer-documento` (S2-08b) |

## Public interface

**Cliente (`frontend/src/api/cliente.ts`).** Tipos escritos a mano desde `backend/openapi.json`, como en S1:

- `ValorCorregible<T> = { sistema: T | null; usuario: T | null; efectivo: T | null }`.
- `Documento` añade:
  - `rol`, `version`, `categorias` y `vigencia` (`ValorCorregible | null`; `null` en un ZIP);
  - `calidad: number | null` y `paginas_lectura_deficiente: number[] | null`;
  - `paginas_ocr: { hechas: number; total: number } | null`;
  - `tipo_contenido: "archivo" | "zip"`, `origen_zip_id: string | null`, `ruta_interna: string | null` y
    `rechazados: RechazadoZip[] | null` (S2-02);
  - `reemplaza_a` y `reemplazado_por: string | null` y `trabajo_fallido_id: string | null` (S2-08);
  - `revision: number` (S2-08b).
- `Licitacion.fecha_cierre` y `Licitacion.presupuesto_oficial` son `ValorCorregible`, en el nivel superior
  (`corregir-ficha`); `Licitacion.ficha` no cambia.
- `Licitacion.avisos: Aviso[]`, con `Aviso = { codigo: string; texto: string; detalle: Record<string, unknown> | null }`
  (S2-06).
- Funciones nuevas, todas sobre `/api/v1/licitaciones/{id}`:
  - `corregirFicha(id, cambios: { fecha_cierre?: string | null; presupuesto_oficial?: string | null })`: `PATCH`;
  - `corregirDocumento(id, documentoId, cambios: { rol?, version?, categorias?, vigencia? })`: `PATCH /documentos/{d}`,
    donde un valor fija el del usuario y `null` lo borra;
  - `reemplazarDocumento(id, documentoId, archivo: File)`: `PUT /documentos/{d}` multipart;
  - `retirarDocumento(id, documentoId)`: `DELETE /documentos/{d}`;
  - `reintentarTrabajo(id, trabajoId)`: `POST /trabajos/{t}/reintentar`;
  - `reextraerDocumento(id, documentoId)`: `POST /documentos/{d}/reextraer`.

**Pantalla (`frontend/src/pantallas/DetalleLicitacion.tsx` y componentes nuevos en `frontend/src/pantallas/`).**
Nombres accesibles que usan las pruebas:

- **Cabecera.** `<dl aria-label="Ficha">` con los siete datos, con estos `<dt>`: «Nombre», «Descripción»,
  «Referencia», «Entidad», «Fase», «Fecha de cierre» y «Presupuesto oficial». La fecha y el presupuesto muestran el
  `efectivo`. Un valor del usuario lleva «(corregido)», y el de SECOP II se ve en su `title`.
  - En borrador: botón «Corregir ficha» y formulario `aria-label="Corregir ficha"` con «Fecha de cierre» y
    «Presupuesto oficial», y botones «Guardar» y «Cancelar».
- **Tabla de documentos** (`table` «Documentos»). Columnas: Nombre, Rol, Versión, Categorías, Vigencia, Estado,
  Calidad y Acciones.
  - Calidad: porcentaje entero redondeado (`Math.round(calidad * 100)` y «%»), «—» si es `null`, y «Lectura
    deficiente» si `paginas_lectura_deficiente` no está vacía.
  - Estado: la etiqueta del estado; con un fallo, su causa; con `paginas_sin_extraer`, «Busca a mano sus requisitos
    (páginas n, m)». Sustituye a las columnas «Páginas» y «Notas».
  - Un documento reemplazado se muestra «Retirado», con el enlace «Reemplazado por <nombre>» al nuevo.
  - Un documento ZIP muestra su nombre y «ZIP», sin rol, versión, categorías ni vigencia, y sin «Corregir».
  - Mientras dura el OCR, el estado añade «OCR n de m páginas».
  - Acciones de la fila, solo en borrador: «Corregir», que abre el formulario `aria-label="Corregir documento"` en la
    fila siguiente, con los `select` «Rol», «Versión» y «Vigencia», el grupo de casillas «Categorías», el botón
    «Usar el valor del sistema» por campo (envía `null`) y «Guardar» y «Cancelar»;
    - «Reemplazar», con un `input type="file"` de nombre accesible «Archivo de reemplazo» y el botón «Subir
      reemplazo»;
    - «Retirar», con confirmación `role="alertdialog"` («¿Retirar este documento?») y los botones «Retirar documento» y
      «Cancelar»;
    - «Reintentar», solo con `trabajo_fallido_id`;
    - «Reextraer requisitos», solo `procesado`.
  - Un documento `sin_clasificar` muestra «Falta clasificar».
- **Rechazados.** `<section aria-label="Rechazados">` con una lista de nombre, ZIP de origen y causa (etiqueta de
  `etiquetas.ts`).
- **Avisos.** `<section aria-label="Avisos">` con `role="list"` y un elemento por aviso, con el texto de la API.
- En una licitación publicada no se pintan el formulario de carga, «Corregir ficha» ni ninguna acción de fila.

**Datos de prueba**

- Fixture `frontend/src/aceptacion/fixtures/detalle-borrador.json`: licitación, documentos, rechazados y avisos con
  la misma forma que la API. `crearApiFalsa({ conSesion: true, licitacion: "sembrada" })` lo sirve y atiende las seis
  operaciones de arriba, guardando las llamadas.
- `backend/tests/e2e/sembrado.py` añade `sembrar_borrador_documentos(config: Config, *, publicada: bool = False) ->
  BorradorSembrado`, con `BorradorSembrado(licitacion_id: UUID, codigo: str, documentos: dict[str, UUID])` indexado
  por papel. El borrador lleva ocho documentos (rol, versión y vigencia calculada de cada uno):
  - `definitivo`: `SINT-pliego-definitivo.pdf`, pliego, definitivo, vigente; su texto trae «consorcio» y
    «cuestionario» (avisos de proponentes plurales y de fuente faltante: no hay ningún cuestionario);
  - `proyecto`: `SINT-pliego-proyecto.pdf`, pliego, proyecto, sustituido, **sin propuestas** (así no sale el aviso
    `propuestas_de_documento_no_vigente`);
  - `zip`: `SINT-anexos.zip`, `tipo_contenido: zip`, sin rol, versión, categorías ni vigencia (S2-plan §4.11), con
    `rechazados: [{ruta_interna: "SINT-formato.doc", causa: formato_no_admitido}]`;
  - `desde_zip`: `SINT-anexos.zip/SINT-anexo-tecnico-1.pdf`, hijo del ZIP, anexo técnico, proyecto, vigente;
  - `deficiente`: `SINT-anexo-tecnico-2.pdf`, anexo técnico, proyecto, vigente, con una página de lectura deficiente
    (dos anexos técnicos en versión proyecto sin definitivo: aviso de varias versiones con `{"rol": "anexo_tecnico"}`);
  - `fallido`: `SINT-estudio-previo.pdf`, en lectura fallida, con su trabajo `fallido` y su original en S3 para poder
    reintentar;
  - `adenda`: `SINT-adenda-1.pdf`, adenda, única, vigente;
  - `sin_clasificar`: `SINT-otro.pdf`, sin clasificar.
  Escribe con SQLAlchemy Core sobre las tablas, sin tipos de dominio (S2-plan §4.11), con trabajos `hecho` donde el
  estado es `procesado`, y sube los originales `SINT-` a S3. CLI:
  `uv run python -m tests.e2e.sembrado borrador-documentos [--publicada]`.
- `backend/tests/e2e/test_documentos.py`: escenario «documentos» de `make e2e`.
- `frontend/e2e/detalle-licitacion.spec.ts`: e2e de navegador, que siembra con la CLI como `tabla-requisitos.spec.ts`.

## Decisions

- **Solo consume la API.** Si a la vista le falta un dato, la historia se para y lo anota como hallazgo; no añade
  campos a la API (lo dice el issue).
- **Formularios en la fila**, como el descarte de EBI-153, para que no queden fuera de la pantalla en borradores
  largos.
- **Reintentar usa el trabajo fallido del documento** (ADR-008 §3.5: `POST …/trabajos/{t}/reintentar`). La interfaz
  no reconstruye el id desde el avance.
- **Etiquetas.** Los valores nuevos (roles, versiones, vigencias, causas de rechazo y `sin_clasificar`) se añaden a
  `frontend/src/etiquetas.ts` con la etiqueta del PRD (§5.5 y FR-06). Un valor sin etiqueta se muestra tal cual, como
  en S1.
- **Lo que solo se ve en pantalla** lo cubre el e2e de navegador: la marca «Lectura deficiente», la ruta del ZIP y que
  los formularios de fila quedan en la ventana. Si un ingeniero no puede lanzarlo, se recorre a mano con el guion de la
  demo y se anota en el PR.

## Respuestas de la lectura en frío (DoR, 19-dic)

1. **`trace` (bloqueante).** El escenario `datos-y-operaciones-por-la-api` solo tenía prueba en G3, que `trace` no lee
   (S2-plan §4.11). Sale de la spec y pasa a `tasks.md` §2 como verificación del dev.
2. **Forma de la ficha (bloqueante).** Manda `corregir-ficha`: `Licitacion.fecha_cierre` y
   `Licitacion.presupuesto_oficial` son `ValorCorregible` en el nivel superior, y `ficha` no cambia. El fixture
   `detalle-borrador.json` usa esa forma.
3. **El ZIP padre (bloqueante).** Tiene fila en la tabla. Es `tipo_contenido: zip`, sin rol, versión, categorías ni
   vigencia (S2-plan §4.11), y lleva el `.doc` en sus `rechazados`. El sembrado tiene ocho documentos («Datos de
   prueba»).
4. **G3 con el worker (bloqueante).**
   - Comprueba las respuestas (201, 202 o 204) y el estado final de las operaciones que no llaman al modelo: retirar,
     `PATCH` de documento y ficha.
   - Para agregar, reemplazar, reintentar y reextraer solo comprueba la respuesta y que el documento está en
     `en_cola`, `en_procesamiento` o `procesado`. Así no hay carrera con el worker ni hacen falta grabaciones. Los
     archivos son los PDF `SINT-` de `tests.fabricas.pdf`.
   - La interfaz vuelve a pedir la lista tras cada operación; el escenario de Vitest afirma «En cola» con la API
     simulada.
5. **`Aviso.detalle`.** Es `objeto | null`, como en S2-06.
6. **Sembrado de los avisos.**
   - Rol, versión y vigencia de cada documento quedan en «Datos de prueba».
   - El aviso de varias versiones sale de los dos anexos técnicos en versión proyecto.
   - El proyecto sustituido no tiene propuestas, así que salen exactamente tres avisos.
   - `rol`, `version`, `categorias` y `vigencia` son `ValorCorregible | null`.
7. **Reemplazado.** Se muestra como «Retirado», con el enlace «Reemplazado por <nombre>» al nuevo. El escenario se
   ajusta.
8. **Columnas.** La causa del fallo y `paginas_sin_extraer` van en la columna «Estado».
9. **Nombres accesibles y formatos.**
   - Fijados en «Public interface»: «Archivo de reemplazo» y «Subir reemplazo»; «Retirar documento» y «Cancelar» en
     el `alertdialog`; casillas «Categorías»; «Usar el valor del sistema» envía `null`.
   - Los siete `<dt>` de la ficha.
   - La calidad es un porcentaje entero redondeado.
10. **Nombres fijados.** Actualizados: S2-02 (`tipo_contenido`, `origen_zip_id`, `ruta_interna`, `rechazados`),
    S2-08 (`trabajo_fallido_id`, `reemplazado_por`) y S2-08b (`revision`).
11. **Linear y Contact set.** El orden del lote 2 cubre la dependencia de EBI-154, sin relación de bloqueo. Se añade
    `backend/tests/e2e/conftest.py` al Contact set por si `sembrar_borrador_documentos` necesita algo de
    `Aplicacion`.
