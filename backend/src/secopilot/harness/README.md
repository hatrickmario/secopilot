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
- Modo partición (EBI-102): `python -m secopilot.harness.eval --conjunto dev --salida <dir> [--repeticiones N]
  [--api URL]`. No se combina con `--proceso`, `--pliego`, `--gold`, `--tramo` ni `--humo`; `--conjunto test` se
  rechaza hasta S8-02.
  - La carpeta del gold set sale de `SECOPILOT_GOLD_DIR` (la exporta `make`; los agentes no la leen). Recorre
    `dev/anotaciones/<código>.json` por orden de código (los archivos con `__` son pares) y sube todos los archivos de
    `<código>/1-Pliegos/`, sin ocultos ni `desktop.ini`. Todos los gold se comprueban antes del primer borrador.
  - La API guarda el nombre base: si dos documentos de un proceso quedan con el mismo nombre, para con un error. También
    para si la API rechaza un archivo o si el gold anota un documento que no queda en la API.
  - Escribe `<fecha>-<código>.md` y `.json` por proceso y `<fecha>-dev.md` y `.json` con la suma de numeradores y
    denominadores. Además de lo de arriba: precedencia por documento de origen, texto nativo u OCR, tiempos de OCR y
    celdas de tabla leídas por OCR. Las métricas son de la primera repetición.
  - `make eval CONJUNTO=dev` con documentos escaneados necesita `make ocr` en marcha y la API y el worker con
    `SECOPILOT_MOTOR_OCR=http`. Con el motor por defecto esas páginas no se leen; `ocr.paginas` del informe dice cuántas
    requerían OCR y `segundos_por_pagina` sale `null`.
  - Formato del gold v1 (`gold.leer_gold_v1`):

    ```json
    {
      "muestreo_especificaciones": true,
      "documentos": {"<nombre en la API>": {"tramo": [1, 68]}, "<zip>/<ruta interna>": null},
      "requisitos": [{"id": "A01", "documento": "…", "pagina": 12, "texto": "…", "tipo": "habilitante",
                      "categoria": "juridica"}],
      "celdas": [{"documento": "…", "pagina": 2, "fila": "…", "encabezado": "…", "valor": "…"}]
    }
    ```

    `null` o `{"tramo": null}` es el documento entero; `celdas` y `muestreo_especificaciones` son opcionales. Solo se
    mide lo que está en `documentos`, y con muestreo las especificaciones sin pareja no son falsos positivos.
  - Celdas: `fila` debe ser un texto distintivo de su fila (una palabra que se repite en otras filas puede dar por
    buena la celda de otra). Un `encabezado` o un `valor` que contenga ` | ` no se puede medir: es el separador de
    las celdas en la lectura y la celda saldrá como incorrecta.
- `conjunto` (procesos de la partición) y `precedencia` (pura: emparejamiento por documento, precedencia, origen y
  celdas).
- `emparejamiento` y `metricas`: puros (PRD §7.2); `gold` traduce el vocabulario de `eval/guia-anotacion.md` §8
  al de la API y lee el gold v0 y v1; `cliente` es el cliente HTTP sobre `contrato`; `informe` calcula y presenta.
