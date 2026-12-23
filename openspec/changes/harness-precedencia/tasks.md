## 1. Tareas

- [ ] 1.1 `harness.conjunto`: procesos de la partición y documentos de cada uno
- [ ] 1.2 `gold.leer_gold_v1` con documentos, tramos, celdas y muestreo de especificaciones
- [ ] 1.3 `--conjunto` en `eval.py`: varios documentos por borrador, esperas e informe por proceso y de la partición
- [ ] 1.4 `harness.precedencia`: precedencia, desglose por origen y celdas (puro, 100 % de ramas)
- [ ] 1.5 Tiempos de OCR por repetición en el informe y secciones nuevas del Markdown
- [ ] 1.6 `harness/README.md` con el modo partición, el formato del gold v1 y el OCR real (`make ocr`, `SECOPILOT_MOTOR_OCR=http`)
- [ ] 1.7 `ClienteApi.adjuntar` con el tipo MIME deducido del nombre; subida con la ruta relativa a `1-Pliegos/`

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

Ninguna todavía. El PR de la historia anota aquí lo que se aparte de `## Public interface` (L3).
