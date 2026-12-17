Capa 1. Harness de evaluación; habla con la API solo por HTTP y solo importa `contrato` (ADR-008 §3.15).

- `comprobaciones_locales`: comprobaciones de `eval/comprobaciones-locales.md` contra la API levantada (S1-04).
- `eval` (S1-14, harness v0): `python -m secopilot.harness.eval --proceso <código> --pliego <ruta> [--gold <ruta>
  --tramo <desde>-<hasta>] [--repeticiones N] (con `--gold`, `--tramo` es obligatorio) --salida <dir>`. Lo lanza `make eval`. Escribe
  `<fecha>-<proceso>.md` y `.json` con valores agregados, nunca texto de los documentos ni del gold.
  - Sin `--api`, cada repetición usa un entorno propio (`entorno.entorno_propio`): base `secopilot_eval_<sufijo>`,
    colección `fragmentos_eval_<sufijo>` y bucket `secopilot-eval-<sufijo>`, migraciones, cuentas, API y worker por
    subprocesos; al salir lo para y lo borra, aunque falle. Necesita MariaDB, Qdrant, S3 y `ANTHROPIC_API_KEY`.
  - Con `--api <url>` (y con `--humo`, que equivale a `--proceso SINT-HUMO-001 --repeticiones 2` sin gold) usa esa
    API sin crear nada. Las repeticiones comparten licitación y documento, y el informe lo dice.
  - `--repeticiones 1` deja la coincidencia entre ejecuciones como «no medida».
- `emparejamiento` y `metricas`: puros (PRD §7.2); `gold` traduce el vocabulario de `eval/guia-anotacion.md` §8
  al de la API; `cliente` es el cliente HTTP sobre `contrato`; `informe` calcula y presenta.
