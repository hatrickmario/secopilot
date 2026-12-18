# Design: harness-v0

## Context

ADR-008 §3.15: `harness` solo importa de `secopilot.contrato` y habla con la API por HTTP. PRD §7.2 (emparejamiento),
decisión P3 del planning (gold opcional), `registro-ejecuciones` (S1-12b) para recuentos y duraciones.

## Public interface

Actualizada en el close de S1 (#95) con la interfaz que fijó el run en `tests/aceptacion/test_harness_v0.py`.

- `secopilot.harness.emparejamiento`:
  - `Elemento(id, pagina, texto, orden=0, tipo=None, categoria=None)`, `dataclass(frozen=True)`. `orden` es la
    posición en la página y desempata: gana el de menor `orden`.
  - `solape(extraido: str, anotado: str) -> float`: tras minúsculas y normalizar espacios y saltos de línea,
    longitud de la subcadena común más larga dividida por la longitud del anotado.
  - `emparejar(extraidos, anotados) -> Emparejamiento`: candidatos de la misma página con solape ≥ 0,5 (inclusive),
    tomados de mayor a menor solape; a igualdad, gana la propuesta de menor `orden`. `Emparejamiento` tiene
    `pares: list[Par]` (`Par(extraido, anotado, solape)`), `sin_anotado` (propuestas sin anotado) y `sin_propuesta`
    (anotados sin propuesta).
- `secopilot.harness.metricas`: precisión, recall, exactitud de tipo y categoría, coincidencia entre ejecuciones.
- `secopilot.harness.entorno.Api(http, esperar)`, `dataclass(frozen=True)`: un `httpx.Client` con la cabecera CSRF y
  la función que el harness llama entre dos consultas de estado (en las pruebas, drena la cola).
- `secopilot.harness.eval.ejecutar(argv, *, abrir_api=None, variables=None, hoy=None) -> Path`: mismos argumentos que
  la CLI `python -m secopilot.harness.eval` (`--proceso`, `--pliego`, `--gold`, `--tramo <desde>-<hasta>`,
  `--repeticiones` (2 por defecto), `--salida`, `--api`, `--humo`). Cada repetición llama una vez a `abrir_api()`
  (context manager que da un `Api`). Inicia sesión con `admin` y `variables["SECOPILOT_CLAVE_ADMIN"]`. Devuelve
  `<salida>/<fecha>-<proceso>.md` y escribe junto a él `<fecha>-<proceso>.json`. Lo llama `make eval`, y
  `tools/humo.py` (G6) con `--humo --api <url>` cuando el módulo existe.
- `--gold` exige `--tramo` (`bcd3a78`): el gold solo es exhaustivo dentro del tramo.
- Con `--api` el harness no crea entorno, y la coincidencia entre ejecuciones queda «no medida»
  (`entorno_compartido: true`): la regla de una licitación por código haría que la segunda repetición encontrara la
  misma licitación.
- Con más de dos repeticiones, la coincidencia se calcula por pares consecutivos (1-2, 2-3, …) y se suman. Comparar
  todos los pares queda para S3-08.
- JSON del informe: `proceso`, `fecha`, `procedencia {commit, modelos, prompts, hash_prompts, parametros}`,
  `repeticiones[] {paginas, propuestas, guardados, descartados, por_estado, etapas[{etapa, duracion_s, elementos}],
  duracion_s, tokens_entrada, tokens_salida, coste_usd}`, `gold` (o `null`) `{tramo, anotados, propuestas,
  emparejados, precision, recall, exactitud_tipo, exactitud_categoria, validadas, pendientes, validadas_sin_anotado}`
  y `coincidencia` (o `null`) `{emparejadas, coinciden, proporcion}`. `propuestas` es guardados más descartados del
  pliego completo; las métricas de gold son de la primera repetición y solo cuentan páginas del tramo (inclusive).
- Markdown: sin gold dice «falta el gold»; sin coincidencia medida dice «no medida».
- El gold usa el formato de `eval/guia-anotacion.md` §8 y el harness traduce su vocabulario al de la API: tipo
  `ponderable`→`criterio_ponderable`, `especificacion`→`especificacion_tecnica`, `documento`→`documento_obligatorio`,
  `habilitante`→`habilitante`; categoría `equipo`→`equipo_de_trabajo`, el resto igual.

## Decisions

- Entorno propio por repetición (base de datos, colección y **bucket propio**, `SECOPILOT_S3_BUCKET`, con sufijo
  aleatorio), como G3, para no chocar con la regla de una licitación por código (S1-03). No hay variable de prefijo
  de S3; puede llegar ahora que las variables `SECOPILOT_S3_*` están en `Config` (close de S1) (#95, MJ, 17-dic).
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
     - la base `secopilot_eval_<sufijo>`, la colección `fragmentos_eval_<sufijo>` y el bucket `secopilot-eval-<sufijo>`;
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
