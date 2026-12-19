# Design: harness-precedencia

## Context

- `harness-v0` (archivado el 18-dic):
  - `secopilot.harness.eval.ejecutar(argv, *, abrir_api, variables, hoy)`;
  - el emparejamiento uno a uno por página y solape;
  - `informe.metricas_gold` y el informe JSON y Markdown, solo con valores agregados.
- `eval/gold/plan.md` §1 y §2 (particiones y carpeta local, `dev/anotaciones/<código>.json`) y §6 (anotación por
  tramos y especificaciones técnicas muestreadas). `eval/guia-anotacion.md` §8 (formato v0).
- Decisiones de `backlog/sprints/S2-plan.md`: §4.5 (OCR y tiempos en la ejecución) y §4.7 (vigencia, `ValorCorregible`
  y `documento_vigente`).
- Empieza cuando S2-06 (`precedencia-documentos`) está fusionada (lote 1, #16). Para medir de verdad necesita además
  el gold de S2-11. Las pruebas usan un gold sintético y una API simulada: **ninguna prueba ni agente lee la carpeta
  del gold set**.

## Dependencias

| Dato | Lo fija |
|---|---|
| `Documento.rol`, `version` y `vigencia` (`efectivo`) y `Requisito.documento_vigente` | `clasificar-documentos` (S2-05) y `precedencia-documentos` (S2-06) |
| Páginas leídas por OCR de un documento: `Documento.paginas_requieren_ocr`, la lista de páginas sin texto nativo | `ocr-segundo-plano` (S2-04) |
| Tiempos de OCR en la ejecución: `Ejecucion.ocr_segundos_por_pagina` y `ocr_paginas_en_paralelo` | `ocr-segundo-plano` (S2-04) |
| `texto_extraccion` de los bloques `fila_tabla` en `GET …/documentos/{d}/bloques` | `normalizar-tablas` (EBI-135) |
| Claves del gold v1 (`documento`, `documentos`, `celdas`, `muestreo_especificaciones`) y nombre del archivo de anotación (propuesta: `<código completo>.json`, p. ej. `CO1.NTC.10633812.json`) | Guía de anotación v1 (S2-11, Fabián, que lo confirma sobre la carpeta real) |

Si un nombre cambia en su change, el PR de esta historia lo anota en `## Desviaciones`.

## Public interface

**CLI** (`python -m secopilot.harness.eval`):

- Modo partición: `--conjunto dev --salida <dir> [--repeticiones N] [--api URL]`.
  - `--conjunto` es excluyente con `--proceso`, `--pliego`, `--gold`, `--tramo` y `--humo` (error de uso).
  - `--conjunto test` da un error de uso: la partición `test` se ejecuta una sola vez, en S8-02.
  - La carpeta del gold set sale de `variables["SECOPILOT_GOLD_DIR"]`. Si falta o no existe: `ErrorHarness`, código 1.
- El modo de un proceso no cambia.
- `make eval CONJUNTO=dev [REPETICIONES=2]`, del PR de planning:
  `cd backend && uv run --locked python -m secopilot.harness.eval --conjunto "$(CONJUNTO)" --repeticiones
  $(REPETICIONES) --salida ../eval/corridas`. Falla con aviso (`requiere_modulo`) hasta que exista
  `secopilot.harness.conjunto`.

**Módulos nuevos** (los que usan las pruebas):

- `secopilot.harness.conjunto`:
  - `procesos_de(raiz: Path, conjunto: str) -> list[ProcesoGold]`;
  - `ProcesoGold(codigo: str, gold: Path, documentos: list[Path])`.
  - Recorre `raiz/<conjunto>/anotaciones/*.json`, salvo los que llevan `__`, que son pares, y por orden de código. El
    nombre del archivo es `<código completo>.json` (propuesta, que confirma S2-11).
  - Los documentos son los archivos regulares bajo `raiz/<código>/1-Pliegos/`, recursivos, sin ocultos ni
    `desktop.ini`, por ruta.
- `secopilot.harness.gold.leer_gold_v1(ruta) -> GoldV1`, puro, con `requisitos: list[ElementoDoc]`,
  `documentos: Mapping[str, Tramo | None]`, `celdas: list[Celda]` y `muestreo_especificaciones: bool`. Mantiene
  `leer_gold` (v0) para el modo de un proceso.
  - `ElementoDoc(id: str, documento: str, pagina: int, texto: str, tipo: str, categoria: str)`, todos obligatorios.
  - `Celda(documento: str, pagina: int, fila: str, encabezado: str, valor: str)`, todos obligatorios y no vacíos.
  - `Tramo(desde: int, hasta: int)`, con `1 <= desde <= hasta`; `null` significa el documento entero.
- `secopilot.harness.cliente.ClienteApi.adjuntar(licitacion_id, nombre, contenido)` deduce el tipo MIME del nombre
  (`mimetypes.guess_type`, y `application/octet-stream` si no lo sabe), en lugar de fijar `application/pdf`. En el
  modo partición, cada archivo se sube con su ruta relativa a `1-Pliegos/` como nombre (`sub/archivo.pdf`).
- `secopilot.harness.precedencia`, puro:
  - `metricas_precedencia(anotados, documentos_api, propuestas) -> dict`;
  - `metricas_por_origen(anotados, propuestas, paginas_ocr) -> dict`;
  - `metricas_celdas(celdas, bloques) -> dict`.

**Gold v1** (propuesta para la guía v1 de S2-11):

```json
{
  "proceso": "CO1.NTC.…",
  "muestreo_especificaciones": true,
  "documentos": {"<nombre del archivo>": {"tramo": [1, 68]}},
  "requisitos": [{"id": "A01", "documento": "<nombre del archivo>", "pagina": 12, "texto": "…", "tipo": "habilitante", "categoria": "juridica"}],
  "celdas": [{"documento": "<nombre>", "pagina": 2, "fila": "<texto que identifica la fila>", "encabezado": "…", "valor": "…"}]
}
```

- `documento` es el nombre con el que el documento queda en la API; para un archivo de un ZIP, con su ruta interna.
- Solo se miden los documentos que aparecen en `documentos`. Con `null` se anotó entero; con un tramo, solo esas
  páginas. Las propuestas de los documentos que no aparecen no cuentan ni como acierto ni como falso positivo.
- Con `muestreo_especificaciones`, las propuestas `especificacion_tecnica` sin pareja no cuentan como falsos
  positivos.

**Informe**

- JSON por proceso: las claves de `harness-v0`, más:
  - `"conjunto": "dev"`;
  - `"documentos"`: cuántos se subieron;
  - en cada repetición, `"ocr": {"paginas": int, "segundos_por_pagina": float | null, "paginas_en_paralelo": int |
    null}`;
  - en `"gold"`, `"por_origen": {"nativo": M, "ocr": M}` con `M = {anotados, propuestas, emparejados, precision,
    recall}`, `"precedencia": {"aplica": bool, "numerador", "denominador", "proporcion", "con_propuesta_de_sustituido",
    "propuestas_de_sustituido_sin_contar"}` y `"celdas": {"medido": bool, "correctas", "total", "proporcion", "tildes_distintas"}`.
- `<fecha>-dev.json`:
  - `{"conjunto": "dev", "fecha", "procesos": [{"proceso", "informe": "<archivo>"}], "agregado": {…}}`;
  - el agregado suma numeradores y denominadores de todos los procesos (micropromedio).
- El Markdown de cada informe añade una sección por métrica. Nunca lleva texto de los documentos ni del gold.

## Decisions

- **Emparejar por documento.** Con varios documentos, la página sola es ambigua. Se empareja como en `harness-v0`,
  pero dentro de cada documento: el `documento` del gold contra el `documento_nombre` de la propuesta.
  - La precisión y el recall solo usan las propuestas que cuentan (`documento_vigente`).
  - Solo cuentan las de los documentos y tramos que aparecen en `documentos` del gold.
  - El harness pide todas las propuestas de la API, también las de documentos no vigentes, porque la precedencia las
    necesita.
- **Precedencia.**
  - El denominador son los requisitos del gold en un documento cuya versión efectiva es `definitivo`, y que tiene en el
    proceso otro documento del mismo rol efectivo en versión `proyecto`.
  - Se mide sobre todas las propuestas que devuelve la API, también las que no cuentan.
  - Un requisito entra en el numerador si alguna propuesta que cuenta lo empareja por texto (solape ≥ `UMBRAL`, sin
    mirar la página) en el definitivo, y ninguna que cuenta lo empareja en un documento `proyecto` del mismo rol.
  - Una propuesta del proyecto (sustituido) que cuenta es un error: suma en `con_propuesta_de_sustituido`.
  - Una propuesta del proyecto que no cuenta no resta; se informa en `propuestas_de_sustituido_sin_contar`. Con S2-06
    lo normal es 0, porque el sustituido no se extrae; si aparecen, se extrajo antes de quedar sustituido.
  - No compara valores: S3-02 trae los atributos y el 0,90 se comprueba en S3-08.
- **Origen de la página.** Es OCR si la página está en `paginas_requieren_ocr` de su documento; si no, es nativo. Una
  unidad de DOCX, XLSX o HTML (§4.3) cuenta como nativa.
- **Celdas.** Una celda es correcta si algún bloque `fila_tabla` de esa página y documento:
  - contiene el texto de `fila`;
  - y tiene en su `texto_extraccion` el par `encabezado: valor`, comparando tras normalizar espacios y mayúsculas.
  Si solo coincide al quitar además las tildes, cuenta en `tildes_distintas` y no como correcta (revisión de S0-05 del
  autor, 13-dic). Solo se miden las celdas de páginas leídas por OCR.
- **Esperas.** Por repetición, hasta que ningún documento esté `en_cola` o `en_procesamiento` (también los hijos de un
  ZIP) y la ejecución termine. `ESPERA_MAXIMA_S` (3.600 s) se aplica por proceso: con 98 páginas de OCR a unos 10 s,
  un proceso tarda unos 16 minutos.
- **El gold v0 sigue sirviendo** en el modo de un proceso. En el modo partición se exige el v1: un gold sin
  `documento` en sus requisitos da `GoldInvalido`, sin copiar texto del gold en el mensaje.

## Respuestas de la lectura en frío (DoR, 19-dic)

1. **Qué propuestas mide la precedencia (bloqueante).**
   - Todas las que devuelve la API, también las de documentos no vigentes.
   - Un requisito acierta si su propuesta emparejada viene del definitivo y cuenta.
   - Una propuesta del sustituido que cuenta es un error (`con_propuesta_de_sustituido`). Las que no cuentan se
     informan aparte, sin restar.
   - Así la métrica detecta una fuga de la precedencia, no solo el recall del definitivo. Hay un escenario nuevo,
     «Propuesta del sustituido que no cuenta».
2. **Documentos no anotados (bloqueante).** Solo se mide lo que aparece en `documentos` del gold. Las propuestas de los
   demás no dan falsos positivos.
3. **Formato del gold.**
   - `ElementoDoc`, `Celda` y `Tramo` quedan definidos en «Public interface».
   - El archivo de anotación se llama `<código completo>.json` (propuesta). Lo confirma Fabián en S2-11 sobre la
     carpeta real, que los agentes no leen; si cambia, va en `## Desviaciones`.
4. **Nombre de subida y tipo MIME.**
   - Cada archivo se sube con su ruta relativa a `1-Pliegos/`, así que dos archivos con el mismo nombre base no
     chocan.
   - `ClienteApi.adjuntar` deduce el tipo MIME del nombre: PDF, DOCX, XLSX, HTML y ZIP.
5. **`--api`.** Se acepta que reutilice el borrador del mismo código; la coincidencia ya sale «no medida».
6. **OCR real.** `harness/README.md` documenta que `make eval CONJUNTO=dev` necesita `make ocr` en marcha y la API y el
   worker con `SECOPILOT_MOTOR_OCR=http`. Con el motor por defecto, las páginas escaneadas no se leen y el informe lo
   muestra en `ocr.paginas`.
7. **Linear.** La relación con S2-11 pasa a «relacionado» (la cambia la sesión del planning). El plan lo permite: se
   implementa con gold sintético y solo la medida real espera a S2-11.
