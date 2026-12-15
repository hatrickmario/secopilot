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

## Respuestas de la lectura en frío (DoR, 15-dic)

1. **Pliego y respuesta de SECOP II.**
   - El ingeniero da la ruta absoluta del pliego: `--pliego <ruta>` (`make eval PLIEGO=<ruta>`).
   - La ficha sale de la grabación `backend/tests/grabaciones/secop/<codigo>.json`, porque el entorno que levanta
     el harness arranca la API con `SECOPILOT_CLIENTE_SECOP=reproducir`.
2. **Entorno propio y procesos.** Lo hace `secopilot.harness.entorno`, que usa subprocesos y clientes de
   MariaDB, Qdrant y S3, sin importar ningún módulo de `secopilot` salvo `contrato`.
   - **Crea:**
     - la base `secopilot_eval_<sufijo>`, la colección `fragmentos_eval_<sufijo>` y el prefijo `eval/<sufijo>/`;
     - las migraciones;
     - las cuentas, con `crear_cuenta --desarrollo`.
   - **Levanta** la API (`127.0.0.1`, puerto libre) y el worker con `SECOPILOT_CLIENTE_MODELO=anthropic`.
   - **Al terminar,** lo para y lo borra todo.
   - Inicia sesión con `admin` y `SECOPILOT_CLAVE_ADMIN`.
   - Con `--api <url>` (humo) no crea nada y usa esa API.
3. **Gold.**
   - El formato es el de `eval/guia-anotacion.md` §8, sin cambios: `requisitos[{id, pagina, texto, tipo,
     categoria, …}]`.
   - El tramo se da con `--tramo <desde>-<hasta>` (`make eval TRAMO=…`), tomado de `eval/piloto/tramo.md`.
   - El ingeniero da la ruta con `--gold <ruta>` (`make eval GOLD=…`).
   - Como el harness adjunta un solo documento, «mismo documento» siempre se cumple y solo se compara la página.
   - Esto sustituye la frase sobre `SECOPILOT_GOLD_DIR`.
4. **Coincidencia entre ejecuciones.**
   - `make eval` ejecuta el flujo `--repeticiones 2` (por defecto), cada vez en un entorno nuevo, y empareja las
     propuestas de las dos.
   - `--repeticiones 1` ahorra coste, y el informe dice entonces «no medida».
   - El coste doble es el que pide el criterio del issue.
5. **`--humo`.** Equivale a `--proceso SINT-HUMO-001 --pliego <ruta> --repeticiones 2`, sin gold, contra `--api`.
   - `tools/humo.py` genera el PDF con `tests.fabricas.pdf.pliego_sint_s1()`, arranca la API con
     `SECOPILOT_CLIENTE_SECOP=reproducir` y crea las cuentas.
   - La ficha `SINT-HUMO-001.json` la deja el PR de planning en las grabaciones de SECOP II.
   - Las respuestas del modelo son las grabaciones de S1-06 y S1-07 del mismo PDF.
6. **Detalles.**
   - El informe se escribe en `--salida` como `<fecha>-<proceso>.md` y `.json`. `make eval` usa `eval/corridas/`,
     y el ingeniero lo sube en el close.
   - El desempate usa el orden del bloque (`Bloque.orden`), que se consulta una vez por `GET …/bloques`.
   - `ClienteApi(http: httpx.Client)`. En las pruebas, `fastapi.testclient.TestClient(crear_app(contenedor))`.
   - Las pruebas de informe llevan `fr("FR-26")` y `fr("FR-27")`.
