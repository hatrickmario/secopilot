# Design: descomprimir-zip

## Context

FR-02, ADR-008 §3.7 (etapas), §3.12 (límites de ZIP) y §3.13 (fábricas de ZIP hostiles), ADR-008 §3.15 tal como lo deja
el PR de planning (la descompresión vive en `servicios/`, P4). Diseño común en `backlog/sprints/S2-plan.md` §4.1
(subida común), §4.2 (`escribir_en_borrador`) y §4.9 (fábricas).

## Public interface

- **Subida.** `POST /api/v1/licitaciones/{licitacion_id}/documentos` y `POST /api/v1/repositorio/documentos` aceptan
  `.zip` además de los formatos de `formatos_admitidos`. La firma de un ZIP es `PK\x03\x04` (o `PK\x05\x06` si está
  vacío) en los primeros bytes. Un `.zip` se guarda como un documento más con `tipo_contenido = "zip"` y estado
  `en_cola`; la respuesta (`ResultadoSubida`) lo lista en `guardados`. Solo se expande la extensión `.zip`: un `.docx`
  o un `.xlsx` (que son ZIP por dentro) nunca se expanden.
- **`Documento`** (contrato) añade:
  - `tipo_contenido: "archivo" | "zip"`;
  - `origen_zip_id: UUID | null`: el documento ZIP del que sale (el inmediato, si está anidado);
  - `ruta_interna: str | null`: la ruta dentro del ZIP adjuntado, sin su nombre, con los ZIP anidados separados por
    `/`, por ejemplo `Proveedor 1.zip/SINT-cotizacion.pdf`;
  - `rechazados: list[RechazadoZip] | null`: solo en un documento ZIP ya expandido; `[]` si no rechazó nada.
  - El `nombre` de un documento que sale de un ZIP es `<nombre del ZIP adjuntado>/<ruta_interna>`, por ejemplo
    `07. Cotizaciones.zip/Proveedor 1.zip/SINT-cotizacion.pdf`, recortado por `dominio.documentos.nombre_con_ruta`.
- **`nombre_con_ruta(ruta: str) -> str`** (dominio): recorta por la izquierda a 1.000 caracteres y conserva la
  extensión. `documentos.nombre`, `documentos_empresa.nombre` y `ruta_interna` pasan a `String(1000)`.
- **`RechazadoZip`**: `{ruta_interna: str, causa: Causa, existente_id: UUID | null}`; `existente_id` solo en
  `duplicado`, como el rechazo de la subida.
- **`Causa`** (contrato y dominio) añade `zip_ruta_insegura` y `zip_limite_excedido`. Las de antes no cambian.
- **Causa de fallo** de la etapa `lectura` de un ZIP: `lectura:zip_ilegible` (el ZIP adjuntado no se puede abrir).
  Un ZIP anidado corrupto es un rechazo de esa entrada con la causa nueva `zip_ilegible`.
- **`GET …/documentos`** devuelve los documentos hijos y el ZIP; el ZIP no tiene bloques ni requisitos y su estado
  pasa a `procesado` cuando termina su expansión (el de sus hijos va por su cuenta).
- **Servicio**: `servicios.zip.expandir(contenido: bytes, *, limites: LimitesZip, formatos_admitidos:
  Collection[str], huellas_existentes: Collection[str], limite_archivo_bytes: int, directorio: Path) -> Expansion`,
  puro salvo por el directorio temporal que recibe. `Expansion = {archivos: list[ArchivoDeZip], rechazados:
  list[RechazadoZip]}`; `ArchivoDeZip = {ruta_interna, ruta_temporal: Path, huella, tamano_bytes}`: el contenido
  se queda en el temporal, nunca en memoria. `LimitesZip` se construye desde los umbrales
  (`zip_entradas_max`, `zip_anidamiento_max`, `zip_descomprimido_max_gb`, `zip_razon_compresion_max`).
- **`ResultadoExpansion`** (nuevo `ResultadoEtapa` en `dominio/resultados.py`): hijos (fila y clave de S3) y
  rechazos. Lo escribe `AlmacenTrabajos.cerrar`.
- **Fábricas** (`backend/tests/fabricas/zip.py`, nombres `SINT-`):
  - `zip_sint(archivos: Mapping[str, bytes]) -> bytes`: un ZIP con esas rutas y contenidos (un valor `bytes` de otro
    `zip_sint` da un anidado).
  - `zip_con_ruta_insegura() -> bytes` (`../SINT-fuera.pdf`, `/tmp/SINT-absoluto.pdf` y un PDF válido).
  - `zip_con_enlace() -> bytes` (una entrada enlace simbólico).
  - `zip_bomba(razon: int) -> bytes` (una entrada `SINT-bomba.pdf` con razón de compresión `razon`, junto a un PDF
    válido).
  - `zip_con_entradas(n: int) -> bytes`.
  - `zip_anidado(niveles: int) -> bytes` (un PDF por nivel).
  - `zip_corrupto() -> bytes`.

## Decisions

- **Expansión en el worker, no en la petición.** 2 GB descomprimidos no caben en una petición. La etapa `lectura` del
  documento ZIP llama a `expandir`, sube los originales a S3 durante el procesamiento (sin transacción abierta) y
  devuelve un `ResultadoExpansion`. `AlmacenTrabajos.cerrar` lo escribe en su transacción con el token: comprueba el
  estado de la licitación con `SELECT … FOR UPDATE` (patrón de `publicacion-atomica` para el cierre de las etapas) y
  escribe las filas de los hijos, sus rechazos y los trabajos `lectura` de cada hijo. Si la licitación ya está
  publicada, no escribe nada, el trabajo termina `hecho` y se emite `secopilot.escritura_descartada`; los objetos
  subidos se borran (S2-plan §4.11).
- **Anidados.** Un ZIP dentro de un ZIP se expande en la misma etapa, recursivamente, hasta `zip_anidamiento_max`
  niveles contando el adjuntado como el 1. No se crea documento para el ZIP interno: sus archivos cuelgan del ZIP
  adjuntado (`origen_zip_id`) y su ruta lo nombra.
- **Orden de comprobaciones por entrada:** ruta → límites del ZIP (anidamiento, razón de compresión, tamaño) →
  formato → tamaño del archivo → firma → duplicado. La primera que falla da la causa.
- **Límites.** Entradas y descomprimido total se cuentan sobre todo el árbol: si se superan, el documento ZIP queda
  `procesado` con un único rechazado `{ruta_interna: "", causa: zip_limite_excedido}` y no produce documentos. La razón de compresión y el
  anidamiento se comprueban por entrada: solo esa entrada se rechaza. El tamaño por archivo descomprimido es
  `subida_max_archivo_mb`, con causa `tamano_excedido`. La descompresión lee por trozos y corta en cuanto una entrada
  supera su límite (nunca confía en el tamaño declarado en la cabecera).
- **Rutas.** Se rechazan con `zip_ruta_insegura`: rutas absolutas, con `..`, con unidad de Windows, enlaces simbólicos
  (bits de modo de Unix) y nombres vacíos. Las carpetas no son entradas. `desktop.ini`, `Thumbs.db`, `.DS_Store` y
  `__MACOSX/` se ignoran sin contarlos como rechazados (el dataset trae `desktop.ini`).
- **Directorio temporal.** Cada expansión usa un `tempfile.TemporaryDirectory` propio y nunca escribe con el nombre de
  la entrada: los archivos se guardan con un nombre generado. Así nada puede escribirse fuera, aunque fallara una
  comprobación.
- **Huella y duplicados.** La huella de cada archivo de dentro se compara con las del destino (licitación o
  repositorio) y con las del propio ZIP: el segundo igual es `duplicado`.
- **Formato del ZIP.** `zip` no se añade a `formatos_admitidos` (P4: S2-02 no toca `prompts/`). La subida lo reconoce
  como contenedor por su extensión y por la firma `PK\x03\x04` (o `PK\x05\x06`) en el byte 0, y lo limita con
  `subida_max_archivo_mb` como cualquier archivo.
- **El ZIP es solo contenedor** (S2-plan §4.11): tras su expansión no pasa por más etapas (`clasificacion`,
  `extraccion`, `indexacion`), no tiene rol ni vigencia y no cuenta en las condiciones de publicación; cuentan sus
  hijos.
- **Repositorio.** La versión de la carga del repositorio de los hijos es la del ZIP (ADR-008 §3.7). Los hijos pasan
  por `lectura` e `indexacion` como cualquier documento.
- **Retirar el ZIP** (S2-08) retira también sus hijos; aquí no se implementa.

## Respuestas de la lectura en frío (DoR, 19-dic)

Mandan sobre lo anterior de este archivo. Numeradas como las preguntas del lector.

1. `ruta_interna` no incluye el nombre del ZIP adjuntado; el `nombre` del hijo sí: `<ZIP adjuntado>/<ruta_interna>`.
2. Nueva `dominio.documentos.nombre_con_ruta`, que recorta por la izquierda a 1.000 caracteres conservando la
   extensión; `nombre_base` no se usa para los hijos. Columnas `nombre` y `ruta_interna` a `String(1000)`.
3. `ResultadoExpansion` es un `ResultadoEtapa` nuevo en `dominio/resultados.py` y lo escribe `AlmacenTrabajos.cerrar`
   en su transacción, con `SELECT … FOR UPDATE` del estado de la licitación. Publicada: `hecho` sin escribir y evento
   `secopilot.escritura_descartada` (no `fallido`). Desaparece la causa `lectura:licitacion_publicada`.
4. El escenario «Licitación publicada durante la expansión» sale de la spec: no se provoca por la API. Lo cubren una
   unitaria de `cerrar` (licitación publicada en el almacén en memoria) y la integración G2 del dev.
5. Contact set: se añaden `backend/tests/integracion/**`, `backend/tests/e2e/**` y
   `docs/adr/ADR-008-backend-api.md`.
6. La fila `S2-02-zip` está corregida en el PR de planning: `desktop.ini` se ignora; `FORMATOS.zip` da 8 rechazados
   por `formato_no_admitido` antes de S2-03 y 7 DOCX y 1 XLSX desde S2-03.
7. Orden por entrada: ruta → límites del ZIP (anidamiento, razón, tamaño) → formato → tamaño del archivo → firma →
   duplicado. `zip_bomba` usa la entrada `SINT-bomba.pdf`, así que falla por la razón antes que por la firma.
8. Tras la expansión el ZIP no encadena ninguna etapa (S2-plan §4.11): `cerrar` no encola `extraccion`,
   `indexacion` ni `clasificacion` para un documento con `tipo_contenido = zip`.
9. `demasiadas-entradas`: documento ZIP `procesado` con `rechazados = [{ruta_interna: "", causa:
   zip_limite_excedido}]`.
10. Los hijos se cuentan por `origen_zip_id`; el ZIP aparece además en `GET …/documentos`.
11. No se añade `zip` a `FIRMAS` de los formatos admitidos: la subida comprueba la firma del ZIP en el byte 0 aparte.
    Sí se limita con `subida_max_archivo_mb`.
12. `ArchivoDeZip` devuelve la ruta en el temporal (`ruta_temporal`), no `bytes`.
13. `RechazadoZip` lleva `existente_id` opcional, solo en `duplicado`.
14. ZIP anidado corrupto: rechazo de esa entrada con la causa `zip_ilegible`; el adjuntado corrupto sigue siendo
    `error_lectura` con `lectura:zip_ilegible`.
15. `nombre` y `ruta_interna` en `String(1000)` (respuesta 2).
16. Retirar el ZIP retira sus hijos: lo implementa S2-08 (`operar-documentos`, S2-plan §4.11). Clasificación y
    vigencia excluyen el ZIP por la misma sección del plan.
17. Estimación: 8 puntos, ya en Linear.
