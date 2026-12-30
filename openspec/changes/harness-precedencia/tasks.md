## 1. Tareas

- [x] 1.1 `harness.conjunto`: procesos de la partición y documentos de cada uno
- [x] 1.2 `gold.leer_gold_v1` con documentos, tramos, celdas y muestreo de especificaciones
- [x] 1.3 `--conjunto` en `eval.py`: varios documentos por borrador, esperas e informe por proceso y de la partición
- [x] 1.4 `harness.precedencia`: precedencia, desglose por origen y celdas (puro, 100 % de ramas)
- [x] 1.5 Tiempos de OCR por repetición en el informe y secciones nuevas del Markdown
- [x] 1.6 `harness/README.md` con el modo partición, el formato del gold v1 y el OCR real (`make ocr`, `SECOPILOT_MOTOR_OCR=http`)
- [x] 1.7 `ClienteApi.adjuntar` con el tipo MIME deducido del nombre; subida con la ruta relativa a `1-Pliegos/`

## 2. Lista de pruebas

Aceptación en `backend/tests/aceptacion/test_harness_precedencia.py`, con `@pytest.mark.fr("FR-26")` y
`@pytest.mark.scenario("harness-precedencia:<slug>")`. Usa una carpeta sintética en `tmp_path` (procesos `SINT-`,
gold v1 sintético y documentos de `tests/fabricas`), pasada en `variables`, y una API simulada con `abrir_api`, como
`test_harness_v0.py`. Nunca lee la carpeta real del gold set.

- `harness-precedencia:dos-procesos-en-dev`
- `harness-precedencia:sin-carpeta-del-gold-set`
- `harness-precedencia:particion-test`
- `harness-precedencia:conjunto-y-proceso-a-la-vez`
- `harness-precedencia:precedencia-aplicada`
- `harness-precedencia:requisito-duplicado-desde-el-sustituido`
- `harness-precedencia:propuesta-del-sustituido-que-no-cuenta`
- `harness-precedencia:sin-proyecto-y-definitivo`
- `harness-precedencia:paginas-nativas-y-de-ocr`
- `harness-precedencia:tiempos-de-ocr`
- `harness-precedencia:celdas-anotadas`
- `harness-precedencia:gold-sin-celdas`

Unitarias (dev): tablas de casos de `metricas_precedencia`, `metricas_por_origen` y `metricas_celdas`, y
`leer_gold_v1` con gold inválido.

Comprobación del ingeniero (no CI): `make eval CONJUNTO=dev` cuando S2-11 deje el gold de CO1.NTC.10633812; la salida
va al close de S2.

## Contact set

- `backend/src/secopilot/harness/**`
- `backend/tests/unitarias/test_harness_*.py`

## Contracts changed

none

## Desviaciones

- **Nombres.** La API guarda solo el nombre base al subir, así que la decisión 4 de la lectura en frío no evita los
  choques: `documento` del gold es el nombre tal como queda en la API (un hijo de ZIP, `<zip>/<ruta interna>`). Si dos
  documentos de un proceso acaban con el mismo nombre, el harness para con `ErrorHarness`; no empareja a ciegas. Los
  nombres se comparan en forma NFC.
- **Agregado.** `agregado` usa las claves de `gold` (sin `tramo`) y añade `precedencia`, `por_origen` y `celdas`,
  sumando numeradores y denominadores.
- **Gold v1.** Se admiten `"<doc>": null` y `{"tramo": null}` como documento entero; `celdas` y
  `muestreo_especificaciones` son opcionales. Un requisito o una celda de un documento que no está en `documentos` da
  `GoldInvalido`; fuera de su tramo no se mide. Un documento del gold que no queda en la API da `ErrorHarness`.
- **Celdas.** Se comparan pares enteros partiendo `texto_extraccion` por ` | `, no subcadenas; `fila` se busca en
  palabras completas. «Sin tildes» quita los acentos agudo y grave, no la eñe. Sin celdas en páginas de OCR, «no medido».
- **`documentos`** cuenta los archivos subidos, no los hijos de un ZIP.
- **Precedencia.** `propuestas_de_sustituido_sin_contar` cuenta las del proyecto que no cuentan y emparejan por texto
  con un requisito del denominador, no todas las del proyecto.
- **Claves añadidas.** Cada repetición del modo partición lleva `documentos_con_fallo` (documentos que no quedaron
  `procesado`), para que un fallo no pase por un recall bajo sin aviso.
- **Errores.** `main()` captura también `GoldInvalido` (código 1) y los mensajes de tipo y categoría desconocidos ya no
  copian el valor del gold.
