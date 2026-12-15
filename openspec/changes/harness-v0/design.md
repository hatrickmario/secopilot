# Design: harness-v0

## Context

ADR-008 §3.15: `harness` solo importa de `secopilot.contrato` y habla con la API por HTTP. PRD §7.2 (emparejamiento),
decisión P3 del planning (gold opcional), `registro-ejecuciones` (S1-12b) para recuentos y duraciones.

## Public interface

- `secopilot.harness.emparejamiento.solape(extraido: str, anotado: str) -> float`: tras minúsculas y normalizar
  espacios y saltos de línea, longitud de la subcadena común más larga dividida por la longitud del anotado.
- `secopilot.harness.emparejamiento.emparejar(extraidos, anotados) -> Emparejamiento`: candidatos del mismo documento
  y página con solape ≥ 0,5, tomados de mayor a menor solape; a igualdad, gana la propuesta que aparece antes en la
  página. Devuelve pares, propuestas sin anotado y anotados sin propuesta.
- `secopilot.harness.metricas`: precisión, recall, exactitud de tipo y categoría, coincidencia entre ejecuciones.
- `python -m secopilot.harness.eval --proceso <código> [--gold <ruta>] [--api <url>] --salida <dir>`: lo llama
  `make eval`. Con `--humo --api <url>` hace una corrida corta sobre un proceso `SINT-` contra una API ya levantada
  con `ClienteReproductor`; es lo que llama `tools/humo.py` (G6) cuando el módulo existe.
  La ruta del gold la da el ingeniero por `SECOPILOT_GOLD_DIR`; el código no la construye ni la lee en pruebas.
- Informe `eval/informes/<fecha>-<proceso>.md` (+ `.json`): commit, modelos, versiones de prompts, parámetros,
  recuentos por estado de revisión, validadas sin anotado, propuestas del pliego completo y duración por etapa.

## Decisions

- Entorno propio por ejecución (base de datos, colección y prefijo con sufijo aleatorio), como G3, para no chocar
  con la regla de una licitación por código (S1-03). Lo crea `make eval`, no el harness.
- Las pruebas usan un gold sintético en `tmp_path` y la API en proceso con `ClienteReproductor`; nunca leen
  `SECOPILOT_GOLD_DIR` ni `eval/gold-publico/`.
- Depende de S1-04: `comprobaciones_locales` vive en el mismo paquete `harness/` (archivo distinto).
